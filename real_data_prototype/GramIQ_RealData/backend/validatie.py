"""
Invoercontrole op elk MQTT-bericht van een weegschaal, VOOR het iets verandert.

Een bericht wordt pas verwerkt als het aan alle regels voldoet; anders wordt het
geweigerd met een reden (die geteld en gelogd wordt, zie aiops.py). Zo kan een
leeg, negatief, tekst- of NaN-gewicht de backend niet meer laten crashen, en kan
een weegschaal niet in naam van een andere bak berichten sturen.

Regels:
  * bericht hoogstens 2 KB, geldige UTF-8 JSON, een object (geen lijst/getal)
  * bak_id: 1 tot 3 cijfers, en gelijk aan het laatste deel van het MQTT-topic
  * gewicht_gram: een echt getal (geen tekst, geen true/false), eindig,
    tussen min_gewicht_gram en max_gewicht_gram
  * timestamp: exact 'JJJJ-MM-DD UU:MM:SS'; met tijdcontrole aan bovendien niet
    meer dan 5 minuten in de toekomst en niet ouder dan 1 dag
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import datetime

TIJD_FORMAAT = "%Y-%m-%d %H:%M:%S"
TOPIC_PREFIX = "gramiq/weegschaal/"
_BAK_RE = re.compile(r"^\d{1,3}$")
_TIJD_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


class OngeldigBericht(ValueError):
    """Bericht geweigerd. `reden` is een korte vaste code (voor tellingen en alarmen)."""

    def __init__(self, reden: str, detail: str = ""):
        super().__init__(f"{reden}: {detail}" if detail else reden)
        self.reden = reden
        self.detail = detail


@dataclass(frozen=True)
class Meting:
    bak_id: str           # altijd 2+ cijfers, bv. '01'
    gewicht_gram: float
    timestamp: str        # 'JJJJ-MM-DD UU:MM:SS'
    tijd: datetime


def valideer(topic: str | None, payload: bytes | str | dict, *, min_gewicht: float = -1000.0,
             max_gewicht: float = 100000.0, max_bytes: int = 2048, nu: datetime | None = None,
             max_toekomst_s: int = 300, max_verleden_s: int = 24 * 3600) -> Meting:
    """Controleer één bericht. Geeft een `Meting` terug of gooit `OngeldigBericht`.

    `topic` = MQTT-topic (None bij een rechtstreekse aanroep, dan wordt het niet vergeleken).
    `nu` = klok van de server; None = geen tijdcontrole (demo met gesimuleerde tijd).
    """
    # ---- vorm
    if isinstance(payload, dict):
        data = payload
    else:
        if isinstance(payload, str):
            payload = payload.encode("utf-8", "replace")
        if len(payload) > max_bytes:
            raise OngeldigBericht("te_groot", f"{len(payload)} bytes")
        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise OngeldigBericht("geen_json") from None
    if not isinstance(data, dict):
        raise OngeldigBericht("geen_object")

    # ---- bak_id
    ruw_id = data.get("bak_id")
    if isinstance(ruw_id, bool) or not isinstance(ruw_id, (str, int)):
        raise OngeldigBericht("bak_id_ongeldig")
    ruw_id = str(ruw_id).strip()
    if not _BAK_RE.match(ruw_id):
        raise OngeldigBericht("bak_id_ongeldig", repr(ruw_id)[:20])
    bak_id = ruw_id.zfill(2)
    if topic is not None:
        if not topic.startswith(TOPIC_PREFIX):
            raise OngeldigBericht("topic_ongeldig", topic[:60])
        topic_id = topic[len(TOPIC_PREFIX):]
        if not _BAK_RE.match(topic_id) or topic_id.zfill(2) != bak_id:
            # een weegschaal mag enkel over haar eigen bak berichten (zie ook de ACL van de broker)
            raise OngeldigBericht("topic_bak_verschilt", f"topic {topic_id[:10]!r} vs bak_id {bak_id!r}")

    # ---- gewicht
    g = data.get("gewicht_gram")
    if isinstance(g, bool) or not isinstance(g, (int, float)):
        raise OngeldigBericht("gewicht_geen_getal", type(g).__name__)
    g = float(g)
    if not math.isfinite(g):
        raise OngeldigBericht("gewicht_niet_eindig")
    if g < min_gewicht or g > max_gewicht:
        raise OngeldigBericht("gewicht_buiten_bereik", f"{g:.0f} g")

    # ---- tijdstip
    ts = data.get("timestamp")
    if not isinstance(ts, str) or not _TIJD_RE.match(ts):
        raise OngeldigBericht("tijdstip_ongeldig")
    try:
        tijd = datetime.strptime(ts, TIJD_FORMAAT)
    except ValueError:
        raise OngeldigBericht("tijdstip_ongeldig") from None
    if nu is not None:
        verschil = (tijd - nu).total_seconds()
        if verschil > max_toekomst_s:
            raise OngeldigBericht("tijdstip_toekomst", f"{verschil:.0f} s")
        if -verschil > max_verleden_s:
            raise OngeldigBericht("tijdstip_te_oud", f"{-verschil:.0f} s")

    return Meting(bak_id=bak_id, gewicht_gram=g, timestamp=ts, tijd=tijd)
