"""
Mini MQTT-broker in pure Python, voor de demo (MQTT 3.1.1, geen extra pakketten nodig).

Op de winkel-PC blijft Mosquitto de keuze (`docker-compose up -d`). Deze broker bestaat
zodat `python start.py` overal werkt zonder Docker of een andere installatie.

Ondersteunt wat de simulator en de backend gebruiken: CONNECT, PUBLISH (QoS 0, 1 en 2
worden aangenomen, doorgestuurd als QoS 0), SUBSCRIBE en UNSUBSCRIBE met wildcards
(+ en #), retained berichten, PINGREQ en DISCONNECT. Luistert standaard enkel op deze
computer (127.0.0.1 en ::1), niet op het netwerk.

Beveiliging (zelfde regels als deploy/mosquitto voor productie):
  * login: met MQTT_GEBRUIKERS="backend:wachtwoord,simulator:wachtwoord" (of --gebruikers
    bestand met regels naam:wachtwoord) moet elke klant inloggen; foute login = CONNACK 4.
    Zonder gebruikers: anoniem (enkel voor de demo op deze computer).
  * rechten per gebruiker (ACL):
        backend          mag enkel lezen op gramiq/weegschaal/+
        simulator        mag schrijven op gramiq/weegschaal/<nummer>
        weegschaal-07    mag enkel schrijven op gramiq/weegschaal/07 (zijn eigen bak)
    Een niet-toegelaten publish wordt genegeerd en gelogd, een subscribe krijgt 0x80.
  * pakketten groter dan 64 KB en meer dan 200 gelijktijdige klanten worden geweigerd.
  * optioneel TLS: --cert deploy/certs/broker.crt --sleutel deploy/certs/broker.key

    python mqtt_broker.py              # poort 1883
    python mqtt_broker.py --poort 1884
"""
from __future__ import annotations

import argparse
import asyncio
import hmac
import os
import re
import ssl
import struct
import sys

CONNECT, CONNACK, PUBLISH, PUBACK, PUBREC, PUBREL, PUBCOMP = 1, 2, 3, 4, 5, 6, 7
SUBSCRIBE, SUBACK, UNSUBSCRIBE, UNSUBACK, PINGREQ, PINGRESP, DISCONNECT = 8, 9, 10, 11, 12, 13, 14
MAX_PAKKET = 64 * 1024
MAX_KLANTEN = 200
_WEEGSCHAAL_TOPIC = re.compile(r"^gramiq/weegschaal/(\d{1,3})$")


def mag_publiceren(gebruiker: str | None, topic: str, anoniem: bool) -> bool:
    if anoniem:
        return True
    m = _WEEGSCHAAL_TOPIC.match(topic)
    if not m or gebruiker is None:
        return False
    if gebruiker == "simulator":
        return True
    if gebruiker.startswith("weegschaal-"):
        return gebruiker[len("weegschaal-"):] == m.group(1)
    return False


def mag_abonneren(gebruiker: str | None, filter_: str, anoniem: bool) -> bool:
    if anoniem:
        return True
    return gebruiker == "backend" and filter_ in ("gramiq/weegschaal/+", "gramiq/weegschaal/#")


def lees_gebruikers(bestand: str | None = None) -> dict[str, str]:
    """Gebruikers uit MQTT_GEBRUIKERS ("naam:ww,naam:ww") en/of een bestand (één naam:ww per regel)."""
    regels = [r for r in os.environ.get("MQTT_GEBRUIKERS", "").split(",") if r.strip()]
    if bestand:
        with open(bestand, encoding="utf-8") as f:
            regels += [r for r in f.read().splitlines() if r.strip() and not r.startswith("#")]
    uit = {}
    for r in regels:
        naam, _, ww = r.strip().partition(":")
        if naam and ww:
            uit[naam] = ww
    return uit


def past(filter_: str, topic: str) -> bool:
    """Komt `topic` overeen met `filter_` (met + en #)?"""
    if topic.startswith("$") and not filter_.startswith("$"):
        return False
    f, t = filter_.split("/"), topic.split("/")
    for i, deel in enumerate(f):
        if deel == "#":
            return True
        if i >= len(t) or (deel != "+" and deel != t[i]):
            return False
    return len(f) == len(t)


def lengte(n: int) -> bytes:
    out = bytearray()
    while True:
        b, n = n % 128, n // 128
        out.append(b | (128 if n else 0))
        if not n:
            return bytes(out)


def pakket(soort: int, vlaggen: int, inhoud: bytes) -> bytes:
    return bytes([(soort << 4) | vlaggen]) + lengte(len(inhoud)) + inhoud


def tekst(b: bytes) -> bytes:
    return struct.pack("!H", len(b)) + b


class Klant:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader, self.writer = reader, writer
        self.id = "?"
        self.gebruiker: str | None = None
        self.abonnementen: set[str] = set()
        self.keepalive = 0

    def stuur(self, data: bytes):
        if not self.writer.is_closing():
            self.writer.write(data)


class Broker:
    def __init__(self, stil: bool = False, gebruikers: dict[str, str] | None = None):
        self.gebruikers = gebruikers or {}
        self.anoniem = not self.gebruikers
        self.klanten: set[Klant] = set()
        self.bewaard: dict[str, bytes] = {}   # retained berichten: topic -> payload
        self.stil = stil
        self.aantal = 0

    def log(self, *a):
        if not self.stil:
            print(*a, flush=True)

    async def lees(self, k: Klant):
        kop = await k.reader.readexactly(1)
        waarde, factor = 0, 1
        for _ in range(4):
            b = (await k.reader.readexactly(1))[0]
            waarde += (b & 127) * factor
            if not b & 128:
                break
            factor *= 128
        else:
            raise ValueError("ongeldige pakketlengte")
        if waarde > MAX_PAKKET:
            raise ValueError(f"pakket te groot ({waarde} bytes)")
        return kop[0] >> 4, kop[0] & 15, (await k.reader.readexactly(waarde) if waarde else b"")

    async def behandel(self, reader, writer):
        k = Klant(reader, writer)
        try:
            soort, _, data = await asyncio.wait_for(self.lees(k), timeout=10)
            if soort != CONNECT:
                return
            n = struct.unpack("!H", data[:2])[0]
            pos = 2 + n
            niveau, vlaggen = data[pos], data[pos + 1]
            k.keepalive = struct.unpack("!H", data[pos + 2:pos + 4])[0]
            pos += 4
            n = struct.unpack("!H", data[pos:pos + 2])[0]
            k.id = data[pos + 2:pos + 2 + n].decode("utf-8", "replace") or f"klant-{id(k):x}"
            pos += 2 + n
            if niveau not in (3, 4):
                k.stuur(pakket(CONNACK, 0, b"\x00\x01"))   # protocolversie niet ondersteund
                return
            if vlaggen & 0x04:                               # will topic + will message overslaan
                for _ in range(2):
                    n = struct.unpack("!H", data[pos:pos + 2])[0]
                    pos += 2 + n
            gebruiker = wachtwoord = None
            if vlaggen & 0x80:
                n = struct.unpack("!H", data[pos:pos + 2])[0]
                gebruiker = data[pos + 2:pos + 2 + n].decode("utf-8", "replace")
                pos += 2 + n
            if vlaggen & 0x40:
                n = struct.unpack("!H", data[pos:pos + 2])[0]
                wachtwoord = data[pos + 2:pos + 2 + n]
            if not self.anoniem:
                juist = self.gebruikers.get(gebruiker or "", "")
                # altijd vergelijken (ook bij een onbekende gebruiker): geen timing-lek
                ok = hmac.compare_digest((wachtwoord or b""), juist.encode()) and gebruiker in self.gebruikers
                if not ok:
                    self.log(f"[mqtt] login geweigerd voor {gebruiker!r} ({k.id})")
                    k.stuur(pakket(CONNACK, 0, b"\x00\x04"))   # foute gebruikersnaam of wachtwoord
                    await k.writer.drain()
                    return
            k.gebruiker = gebruiker
            if len(self.klanten) >= MAX_KLANTEN:
                k.stuur(pakket(CONNACK, 0, b"\x00\x03"))       # server niet beschikbaar
                return
            for ander in [x for x in self.klanten if x.id == k.id]:
                ander.writer.close()                        # zelfde id: de oude verbinding sluiten
            self.klanten.add(k)
            k.stuur(pakket(CONNACK, 0, b"\x00\x00"))
            self.log(f"[mqtt] verbonden: {k.id} ({len(self.klanten)} actief)")
            await self.lus(k)
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.TimeoutError, OSError):
            pass
        except Exception as e:  # noqa: BLE001 - één slechte klant mag de broker niet stoppen
            self.log(f"[mqtt] fout bij {k.id}: {e}")
        finally:
            if k in self.klanten:
                self.klanten.discard(k)
                self.log(f"[mqtt] verbroken: {k.id} ({len(self.klanten)} actief)")
            writer.close()

    async def lus(self, k: Klant):
        while True:
            timeout = k.keepalive * 1.5 if k.keepalive else None
            soort, vlaggen, data = await asyncio.wait_for(self.lees(k), timeout=timeout)
            if soort == PUBLISH:
                qos, retain = (vlaggen >> 1) & 3, vlaggen & 1
                n = struct.unpack("!H", data[:2])[0]
                topic = data[2:2 + n].decode("utf-8", "replace")
                pos = 2 + n
                if qos:
                    pid = data[pos:pos + 2]
                    pos += 2
                    k.stuur(pakket(PUBACK if qos == 1 else PUBREC, 0, pid))
                if not mag_publiceren(k.gebruiker, topic, self.anoniem):
                    self.log(f"[mqtt] {k.gebruiker or k.id} mag niet publiceren op {topic[:60]!r}; genegeerd")
                    await k.writer.drain()
                    continue
                payload = data[pos:]
                if retain:
                    if payload:
                        self.bewaard[topic] = payload
                    else:
                        self.bewaard.pop(topic, None)
                self.verdeel(topic, payload)
            elif soort == PUBREL:
                k.stuur(pakket(PUBCOMP, 0, data[:2]))
            elif soort == SUBSCRIBE:
                pid, pos, codes, nieuw = data[:2], 2, bytearray(), []
                while pos < len(data):
                    n = struct.unpack("!H", data[pos:pos + 2])[0]
                    f = data[pos + 2:pos + 2 + n].decode("utf-8", "replace")
                    pos += 3 + n                                 # + gevraagde QoS
                    if not mag_abonneren(k.gebruiker, f, self.anoniem):
                        codes.append(0x80)                       # geweigerd
                        self.log(f"[mqtt] {k.gebruiker or k.id} mag niet luisteren op {f[:60]!r}")
                        continue
                    k.abonnementen.add(f)
                    nieuw.append(f)
                    codes.append(0)                              # we leveren met QoS 0
                k.stuur(pakket(SUBACK, 0, pid + bytes(codes)))
                if nieuw:
                    self.log(f"[mqtt] {k.id} luistert op {', '.join(nieuw)}")
                for topic, payload in self.bewaard.items():
                    if any(past(f, topic) for f in nieuw):
                        k.stuur(pakket(PUBLISH, 1, tekst(topic.encode()) + payload))
            elif soort == UNSUBSCRIBE:
                pid, pos = data[:2], 2
                while pos < len(data):
                    n = struct.unpack("!H", data[pos:pos + 2])[0]
                    k.abonnementen.discard(data[pos + 2:pos + 2 + n].decode("utf-8", "replace"))
                    pos += 2 + n
                k.stuur(pakket(UNSUBACK, 0, pid))
            elif soort == PINGREQ:
                k.stuur(pakket(PINGRESP, 0, b""))
            elif soort == DISCONNECT:
                return
            # PUBACK/PUBREC/PUBCOMP van klanten: wij sturen enkel QoS 0, dus niets te doen
            await k.writer.drain()

    def verdeel(self, topic: str, payload: bytes):
        self.aantal += 1
        bericht = None
        for k in list(self.klanten):
            if any(past(f, topic) for f in k.abonnementen):
                bericht = bericht or pakket(PUBLISH, 0, tekst(topic.encode()) + payload)
                k.stuur(bericht)


async def draai(poort: int, stil: bool, gebruikers: dict[str, str] | None = None,
               cert: str | None = None, sleutel: str | None = None):
    broker = Broker(stil, gebruikers)
    ctx = None
    if cert:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(cert, sleutel)
    servers = []
    for host in ("127.0.0.1", "::1"):
        try:
            servers.append(await asyncio.start_server(broker.behandel, host, poort, ssl=ctx))
        except OSError as e:
            if host == "127.0.0.1":
                sys.exit(f"[mqtt] kan poort {poort} niet openen ({e}). Draait er al een broker?")
    login = f"login verplicht voor {len(broker.gebruikers)} gebruikers" if broker.gebruikers else "ZONDER login"
    print(f"[mqtt] mini-broker klaar op poort {poort} (enkel deze computer, {login}"
          f"{', TLS' if ctx else ''})", flush=True)
    await asyncio.gather(*(s.serve_forever() for s in servers))


def main():
    ap = argparse.ArgumentParser(description="Mini MQTT-broker voor de GramIQ-demo")
    ap.add_argument("--poort", type=int, default=1883)
    ap.add_argument("--stil", action="store_true", help="geen verbindingen loggen")
    ap.add_argument("--gebruikers", help="bestand met naam:wachtwoord per regel (naast MQTT_GEBRUIKERS)")
    ap.add_argument("--cert", help="servercertificaat voor TLS (bv. deploy/certs/broker.crt)")
    ap.add_argument("--sleutel", help="private sleutel bij --cert")
    a = ap.parse_args()
    try:
        asyncio.run(draai(a.poort, a.stil, lees_gebruikers(a.gebruikers), a.cert, a.sleutel))
    except KeyboardInterrupt:
        print("[mqtt] gestopt.")


if __name__ == "__main__":
    main()
