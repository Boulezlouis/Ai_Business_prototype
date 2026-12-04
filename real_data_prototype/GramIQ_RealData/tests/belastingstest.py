"""
Belastingstest tegen een DRAAIENDE installatie (broker + backend), bv. de pilotopstelling.

Simuleert N weegschalen die elk om de `interval` seconden een meting sturen, plus M
dashboards (tablets) die elke seconde /api/bakken en /api/historiek opvragen, gedurende
`duur` seconden. Meet de responstijden en controleert dat er geen berichten verloren gaan.

    python tests/belastingstest.py --weegschalen 40 --dashboards 10 --duur 120
    python tests/belastingstest.py --url https://gramiq.winkel.lan --gebruiker winkel --wachtwoord ...
           --mqtt-gebruiker simulator --mqtt-wachtwoord ... --tls --ca deploy/certs/ca.crt

Slaagt (exitcode 0) als: p95 van de API < 200 ms, geen HTTP-fouten, en de backend
>= 99% van de verstuurde berichten aanvaard heeft (te zien in /api/aiops).

Alle dashboards komen hier van één IP-adres: zet op de testinstallatie GRAMIQ_RATE_LIMIT=0,
anders meet je de rate limit (429) in plaats van de snelheid.

Let op: gebruik weegschaal-nummers die in de pilot niet bestaan (standaard 101 en hoger),
of draai dit op een testinstallatie, zodat echte metingen niet vermengd raken.
"""
from __future__ import annotations

import argparse
import base64
import json
import ssl
import statistics
import threading
import time
import urllib.request
from datetime import datetime


def http_get(url: str, auth: str | None, ctx) -> tuple[int, float]:
    req = urllib.request.Request(url)
    if auth:
        req.add_header("Authorization", "Basic " + auth)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=10, context=ctx) as r:   # noqa: S310
            r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except Exception:  # noqa: BLE001
        code = 0
    return code, (time.perf_counter() - t0) * 1000


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--gebruiker")
    ap.add_argument("--wachtwoord")
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--mqtt-poort", type=int)
    ap.add_argument("--mqtt-gebruiker")
    ap.add_argument("--mqtt-wachtwoord")
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--ca")
    ap.add_argument("--weegschalen", type=int, default=40)
    ap.add_argument("--eerste-nummer", type=int, default=101)
    ap.add_argument("--interval", type=float, default=10.0, help="seconden tussen twee metingen per weegschaal")
    ap.add_argument("--dashboards", type=int, default=10)
    ap.add_argument("--duur", type=float, default=60)
    a = ap.parse_args()

    import paho.mqtt.client as mqtt
    auth = base64.b64encode(f"{a.gebruiker}:{a.wachtwoord}".encode()).decode() if a.gebruiker else None
    ctx = ssl.create_default_context(cafile=a.ca) if a.url.startswith("https") else None

    def aiops():
        code, _ = http_get(a.url + "/api/health", None, ctx)
        req = urllib.request.Request(a.url + "/api/aiops")
        if auth:
            req.add_header("Authorization", "Basic " + auth)
        with urllib.request.urlopen(req, timeout=10, context=ctx) as r:   # noqa: S310
            return json.load(r)["datakwaliteit"]

    voor = aiops()
    c = mqtt.Client(client_id=f"belastingstest-{time.time_ns()}")
    if a.mqtt_gebruiker:
        c.username_pw_set(a.mqtt_gebruiker, a.mqtt_wachtwoord)
    if a.tls:
        c.tls_set(ca_certs=a.ca)
    c.connect(a.broker, a.mqtt_poort or (8883 if a.tls else 1883), 30)
    c.loop_start()

    stop = time.monotonic() + a.duur
    verstuurd = [0]
    tijden: list[float] = []
    fouten: list[int] = []
    lock = threading.Lock()

    def weegschalen():
        nrs = [str(a.eerste_nummer + i) for i in range(a.weegschalen)]
        gewicht = {n: 10000.0 for n in nrs}
        stap = a.interval / max(len(nrs), 1)
        while time.monotonic() < stop:
            for n in nrs:
                gewicht[n] = max(gewicht[n] - 15, 500)
                c.publish(f"gramiq/weegschaal/{n}", json.dumps(
                    {"bak_id": n, "gewicht_gram": gewicht[n], "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}),
                    qos=1)
                verstuurd[0] += 1
                time.sleep(stap)

    def dashboard():
        while time.monotonic() < stop:
            t0 = time.monotonic()
            for pad in ("/api/bakken", "/api/historiek/01?uren=4", "/api/bestelling"):
                code, ms = http_get(a.url + pad, auth, ctx)
                with lock:
                    tijden.append(ms)
                    if code not in (200, 404):
                        fouten.append(code)
            time.sleep(max(0.0, 1 - (time.monotonic() - t0)))

    draden = [threading.Thread(target=weegschalen)] + [threading.Thread(target=dashboard) for _ in range(a.dashboards)]
    print(f"{a.weegschalen} weegschalen (1 meting / {a.interval:g} s) en {a.dashboards} dashboards, {a.duur:g} s ...")
    for d in draden:
        d.start()
    for d in draden:
        d.join()
    time.sleep(3)
    c.loop_stop()
    c.disconnect()
    na = aiops()

    p95 = statistics.quantiles(tijden, n=20)[-1] if len(tijden) > 20 else max(tijden or [0])
    aanvaard = na["ontvangen"] - voor["ontvangen"]
    geweigerd = na["geweigerd"] - voor["geweigerd"]
    print(f"API: {len(tijden)} verzoeken, p50 {statistics.median(tijden):.0f} ms, p95 {p95:.0f} ms, "
          f"fouten {len(fouten)} {sorted(set(fouten)) if fouten else ''}")
    print(f"MQTT: {verstuurd[0]} verstuurd, {aanvaard} aanvaard, {geweigerd} geweigerd door de backend")
    ok = p95 < 200 and not fouten and geweigerd == 0 and aanvaard >= 0.99 * verstuurd[0]
    print("GESLAAGD" if ok else "NIET GESLAAGD")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
