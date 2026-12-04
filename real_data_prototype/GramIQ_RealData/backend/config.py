"""
Instellingen van de GramIQ-backend, allemaal via omgevingsvariabelen.

Twee modi:

    GRAMIQ_MODUS=demo       (standaard) alles op deze computer, simulator, /docs open.
    GRAMIQ_MODUS=productie  strengere standaarden; de backend WEIGERT te starten als
                            een verplichte beveiligingsinstelling ontbreekt (fail closed).

Overzicht (zie ook productie/TECHNISCH.md):

    GRAMIQ_DASHBOARD_GEBRUIKER / GRAMIQ_DASHBOARD_WACHTWOORD
                            login (HTTP Basic) voor dashboard en API. Verplicht in productie.
    GRAMIQ_BEHEER_WACHTWOORD
                            beheerderscode voor wijzigingen aan weegschalen en producten
                            (header X-GramIQ-Beheer). Medewerkers kunnen met de gewone login
                            enkel lezen en bestellingen bevestigen. Leeg in demo = geen code
                            nodig; leeg in productie = beheer UIT (fail closed). Minstens 12 tekens.
    GRAMIQ_CORS_ORIGINS     komma-lijst van toegelaten origins (standaard: geen, het
                            dashboard draait op hetzelfde adres en heeft CORS niet nodig).
    GRAMIQ_DOCS             1/0: /docs en /openapi.json tonen (standaard 1 in demo, 0 in productie).
    GRAMIQ_RATE_LIMIT       verzoeken per minuut per IP-adres (standaard 1200; 0 = uit). Eén open
                            dashboard vraagt ~180 verzoeken per minuut. Achter een reverse proxy
                            uvicorn met --proxy-headers starten, anders deelt iedereen één IP.
    GRAMIQ_TIJDCONTROLE     1/0: tijdstip van een meting vergelijken met de klok van de server
                            (standaard 0 in demo, want de simulator speelt 2023 af; 1 in productie).
    GRAMIQ_MAX_GEWICHT_GRAM grootste aanvaarde meting (standaard 100000 = bereik van de load cell).
    GRAMIQ_BEWAAR_DAGEN     metingen ouder dan dit worden opgeruimd door ops/onderhoud.py (standaard 400).
    GRAMIQ_ALARM_WEBHOOK    optioneel: URL die een POST krijgt bij een AI-Ops-alarm.
    GRAMIQ_LOG_MAP          map voor logbestanden (standaard data/logs).

    MQTT_HOST, MQTT_POORT   broker (standaard localhost:1883).
    MQTT_GEBRUIKER, MQTT_WACHTWOORD
                            login bij de broker. Verplicht in productie.
    MQTT_TLS                1 = versleuteld verbinden (verplicht in productie).
    MQTT_CA                 pad naar het CA-certificaat van de broker (optioneel, anders systeem-CA's).
"""
from __future__ import annotations

import logging
import logging.handlers
import os
from dataclasses import dataclass, field

HIER = os.path.dirname(os.path.abspath(__file__))


def _bool(naam: str, standaard: bool) -> bool:
    w = os.environ.get(naam)
    if w is None or w.strip() == "":
        return standaard
    return w.strip().lower() in ("1", "true", "ja", "yes", "aan", "on")


def _int(naam: str, standaard: int) -> int:
    try:
        return int(os.environ.get(naam, standaard))
    except ValueError:
        raise OngeldigeInstelling(f"{naam} moet een geheel getal zijn") from None


class OngeldigeInstelling(RuntimeError):
    pass


@dataclass
class Instellingen:
    modus: str = "demo"
    dashboard_gebruiker: str | None = None
    dashboard_wachtwoord: str | None = None
    beheer_wachtwoord: str | None = None
    cors_origins: list[str] = field(default_factory=list)
    docs: bool = True
    rate_limit_per_min: int = 1200
    tijdcontrole: bool = False
    max_toekomst_s: int = 300          # meting mag hoogstens 5 min in de toekomst liggen
    max_verleden_s: int = 24 * 3600    # en hoogstens 1 dag oud zijn (buffer bij wifi-uitval)
    min_gewicht_gram: float = -1000.0  # kleine negatieve waarden = tarra-drift, groter = defect
    max_gewicht_gram: float = 100000.0
    max_bericht_bytes: int = 2048
    bewaar_dagen: int = 400
    alarm_webhook: str | None = None
    log_map: str = os.path.join(HIER, "..", "data", "logs")
    mqtt_host: str = "localhost"
    mqtt_poort: int = 1883
    mqtt_gebruiker: str | None = None
    mqtt_wachtwoord: str | None = None
    mqtt_tls: bool = False
    mqtt_ca: str | None = None

    @property
    def productie(self) -> bool:
        return self.modus == "productie"

    @property
    def login_aan(self) -> bool:
        return bool(self.dashboard_gebruiker and self.dashboard_wachtwoord)

    def problemen(self) -> list[str]:
        """Wat ontbreekt er voor een veilige productie-installatie?"""
        p = []
        if not self.login_aan:
            p.append("GRAMIQ_DASHBOARD_GEBRUIKER en GRAMIQ_DASHBOARD_WACHTWOORD zijn niet ingesteld")
        elif len(self.dashboard_wachtwoord or "") < 12:
            p.append("GRAMIQ_DASHBOARD_WACHTWOORD moet minstens 12 tekens hebben")
        if self.beheer_wachtwoord and len(self.beheer_wachtwoord) < 12:
            p.append("GRAMIQ_BEHEER_WACHTWOORD moet minstens 12 tekens hebben")
        elif self.beheer_wachtwoord and self.beheer_wachtwoord == self.dashboard_wachtwoord:
            p.append("GRAMIQ_BEHEER_WACHTWOORD mag niet gelijk zijn aan het dashboardwachtwoord")
        if not (self.mqtt_gebruiker and self.mqtt_wachtwoord):
            p.append("MQTT_GEBRUIKER en MQTT_WACHTWOORD zijn niet ingesteld (broker zonder login)")
        if not self.mqtt_tls:
            p.append("MQTT_TLS staat uit (gewichten gaan onversleuteld over het netwerk)")
        if "*" in self.cors_origins:
            p.append("GRAMIQ_CORS_ORIGINS mag geen * bevatten")
        if self.docs:
            p.append("GRAMIQ_DOCS staat aan (API-documentatie publiek)")
        return p


def laad() -> Instellingen:
    modus = os.environ.get("GRAMIQ_MODUS", "demo").strip().lower()
    if modus not in ("demo", "productie"):
        raise OngeldigeInstelling("GRAMIQ_MODUS moet 'demo' of 'productie' zijn")
    prod = modus == "productie"
    origins = [o.strip() for o in os.environ.get("GRAMIQ_CORS_ORIGINS", "").split(",") if o.strip()]
    i = Instellingen(
        modus=modus,
        dashboard_gebruiker=os.environ.get("GRAMIQ_DASHBOARD_GEBRUIKER") or None,
        dashboard_wachtwoord=os.environ.get("GRAMIQ_DASHBOARD_WACHTWOORD") or None,
        beheer_wachtwoord=os.environ.get("GRAMIQ_BEHEER_WACHTWOORD") or None,
        cors_origins=origins,
        docs=_bool("GRAMIQ_DOCS", not prod),
        rate_limit_per_min=_int("GRAMIQ_RATE_LIMIT", 1200),
        tijdcontrole=_bool("GRAMIQ_TIJDCONTROLE", prod),
        max_gewicht_gram=float(_int("GRAMIQ_MAX_GEWICHT_GRAM", 100000)),
        bewaar_dagen=_int("GRAMIQ_BEWAAR_DAGEN", 400),
        alarm_webhook=os.environ.get("GRAMIQ_ALARM_WEBHOOK") or None,
        log_map=os.environ.get("GRAMIQ_LOG_MAP") or os.path.join(HIER, "..", "data", "logs"),
        mqtt_host=os.environ.get("MQTT_HOST", "localhost"),
        mqtt_poort=_int("MQTT_POORT", 8883 if _bool("MQTT_TLS", prod) else 1883),
        mqtt_gebruiker=os.environ.get("MQTT_GEBRUIKER") or None,
        mqtt_wachtwoord=os.environ.get("MQTT_WACHTWOORD") or None,
        mqtt_tls=_bool("MQTT_TLS", prod),
        mqtt_ca=os.environ.get("MQTT_CA") or None,
    )
    if i.alarm_webhook and not (i.alarm_webhook.startswith("https://")
                                or (not prod and i.alarm_webhook.startswith("http://"))):
        # geen file://, ftp:// of andere schema's (en in productie enkel versleuteld)
        raise OngeldigeInstelling("GRAMIQ_ALARM_WEBHOOK moet met https:// beginnen")
    if prod and i.problemen():
        raise OngeldigeInstelling(
            "Productiemodus geweigerd, de installatie is niet veilig:\n  - " + "\n  - ".join(i.problemen())
            + "\nZie productie/TECHNISCH.md, of start in demomodus (GRAMIQ_MODUS=demo).")
    return i


def stel_logging_in(inst: Instellingen) -> logging.Logger:
    """Console + roterend logbestand (10 x 5 MB). Logs bevatten geen persoonsgegevens."""
    log = logging.getLogger("gramiq")
    if log.handlers:
        return log
    log.setLevel(os.environ.get("GRAMIQ_LOG_NIVEAU", "INFO").upper())
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(console)
    try:
        os.makedirs(inst.log_map, exist_ok=True)
        bestand = logging.handlers.RotatingFileHandler(
            os.path.join(inst.log_map, "gramiq.log"), maxBytes=5_000_000, backupCount=10, encoding="utf-8")
        bestand.setFormatter(fmt)
        log.addHandler(bestand)
    except OSError as e:  # alleen-lezen schijf: dan enkel de console
        log.warning("Kan geen logbestand openen in %s: %s", inst.log_map, e)
    log.propagate = False
    return log
