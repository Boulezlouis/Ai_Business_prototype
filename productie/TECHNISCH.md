# Technische documentatie

Voor ontwikkelaars en Lidl IT. Uitleg in de code zelf staat in de docstring bovenaan elk bestand.

## Architectuur

```mermaid
flowchart LR
    W["Weegschaal<br/>(firmware)"] -- "MQTT/TLS :8883<br/>gramiq/weegschaal/NN" --> M["Mosquitto<br/>login + ACL"]
    M --> V
    subgraph Backend["backend/ (FastAPI, één proces)"]
        V["validatie.py<br/>invoercontrole"] --> P["main.verwerk<br/>ruisfilter · features"]
        P --> AI["AI-modellen<br/>ai/*.json"]
        P --> DB[("SQLite<br/>database.py")]
        P --> O["aiops.py<br/>kwaliteit"]
        S["beveiliging.py<br/>login · headers · rate limit"] --> API["REST /api/*"]
        API --> DB
    end
    C["Caddy HTTPS :443"] --> S
    T["Dashboard<br/>frontend/dist"] --> C
```

| Map | Inhoud |
|---|---|
| `backend/main.py` | MQTT-client, verwerking, alle API-routes, serveert het dashboard |
| `backend/validatie.py` | Regels voor een geldig weegschaalbericht |
| `backend/beveiliging.py` | HTTP-middleware: login, rate limit, beveiligingsheaders, docs uit |
| `backend/config.py` | Alle instellingen (omgevingsvariabelen), demo- of productiemodus |
| `backend/aiops.py` | Live evaluatie van de voorspellingen, alarmen |
| `backend/database.py` | SQLite-schema, schrijfthread, back-up, bewaartermijn |
| `ai/` | Features (gedeeld door training en backend), training, draagbare modellen (`*.json`, enkel numpy nodig) |
| `mqtt_broker.py` | Mini-broker voor de demo (zelfde beveiligingsregels als Mosquitto in productie) |
| `simulator/` | Speelt echte verkopen af als weegschaalmetingen (demo en tests) |
| `ops/onderhoud.py` | Back-up, herstel, opruimen, controle, AI-Ops-weekrapport |
| `deploy/` | Dockerfile, Compose voor productie, Mosquitto, Caddy, scripts voor certificaten en gebruikers |
| `tests/` | Zie [TESTPLAN.md](TESTPLAN.md) |

## Firmware-contract (weegschaal → backend)

Wat een echte weegschaal moet doen om met GramIQ te werken:

| | |
|---|---|
| Broker | `mqtts://<winkel-pc>:8883`, TLS 1.2+, server verifiëren met `ca.crt` |
| Login | gebruiker `weegschaal-NN`, eigen wachtwoord per weegschaal (`deploy/maak_mqtt_gebruikers.sh`) |
| Topic | `gramiq/weegschaal/NN` (NN = 1 tot 3 cijfers, gelijk aan de login); andere topics worden door de broker geweigerd |
| Frequentie | elke 10 s |
| Bericht (JSON, ≤ 2 KB) | `{"bak_id": "07", "gewicht_gram": 5234.5, "timestamp": "2026-12-04 14:03:20"}` |
| `gewicht_gram` | getal (geen tekst), bruto gewicht in gram, tussen −1.000 en 100.000; de tarra trekt de backend af |
| `timestamp` | lokale tijd `JJJJ-MM-DD UU:MM:SS`, via NTP gesynchroniseerd; in productie hoogstens 5 min voor en 1 dag achter op de server |
| Wifi-uitval | metingen bufferen en daarna in volgorde versturen (≤ 1 dag oud) |

Ongeldige berichten worden geweigerd (reden in `/api/aiops` → `datakwaliteit.geweigerd_per_reden`).
Een nieuwe weegschaal registreert zich vanzelf; koppel er daarna een product aan in het tabblad ⚙️ *Beheer* van het dashboard.

## Configuratie (omgevingsvariabelen)

Volledige lijst met uitleg: docstring van `backend/config.py`. De belangrijkste:

| Variabele | Demo (standaard) | Productie |
|---|---|---|
| `GRAMIQ_MODUS` | `demo` | `productie`: weigert te starten als iets hieronder ontbreekt |
| `GRAMIQ_DASHBOARD_GEBRUIKER` / `_WACHTWOORD` | leeg = geen login | verplicht, wachtwoord ≥ 12 tekens |
| `GRAMIQ_BEHEER_WACHTWOORD` | leeg = beheer zonder code | ≥ 12 tekens, anders dan de filiaallogin; leeg = beheer **uit** |
| `MQTT_GEBRUIKER` / `MQTT_WACHTWOORD` | gezet door `start.py` | verplicht |
| `MQTT_TLS`, `MQTT_CA`, `MQTT_POORT` | uit, -, 1883 | aan, `ca.crt`, 8883 |
| `GRAMIQ_DOCS` | aan | uit |
| `GRAMIQ_TIJDCONTROLE` | uit (simulator speelt 2023 af) | aan |
| `GRAMIQ_RATE_LIMIT` | 1200 per min per IP | 1200 (achter de proxy: uvicorn `--proxy-headers`) |
| `GRAMIQ_CORS_ORIGINS` | leeg | leeg (dashboard draait op hetzelfde adres) |
| `GRAMIQ_BEWAAR_DAGEN` | 400 | 400 |
| `GRAMIQ_ALARM_WEBHOOK` | leeg | `https://…` (Teams/Slack) |
| `GRAMIQ_DB`, `GRAMIQ_LOG_MAP`, `GRAMIQ_DATA` | `data/…` | `/var/lib/gramiq/…`, `/data` |

## API

Alle routes vragen een login (behalve `/api/health`, `/api/sessie`, `/api/login` en `/api/logout`). Het dashboard zelf (HTML/JS) laadt zonder login, maar toont dan enkel de aanmeldpagina. In demomodus staat de interactieve documentatie op `/docs`.

| Route | Doel |
|---|---|
| `GET /api/health` | Monitoring: 200 = ok, 503 = onderdeel stuk (database of MQTT). Zonder login, zonder details |
| `GET /api/sessie`, `POST /api/login`, `POST /api/logout` | Aanmeldpagina: login nodig? aangemeld? Aanmelden zet een sessiecookie (HttpOnly, SameSite=Strict, Secure in productie, 12 u); scripts gebruiken HTTP Basic |
| `GET /api/status` | Versie, modus, modellen geladen, MQTT verbonden (geen paden of geheimen) |
| `GET /api/bakken` | Huidige toestand en voorspelling per bak (dashboard, elke seconde) |
| `GET /api/historiek/{bak}?uren=4` | Gewicht en voorspelling per minuut |
| `GET /api/metingen/{bak}?van=&tot=&limiet=` | Ruwe metingen |
| `GET /api/bestelling` | Bestelvoorstel van vandaag per bak |
| `GET /api/aiops` | Kwaliteit van de AI, datakwaliteit, drift, alarmen ([AIOPS.md](AIOPS.md)) |
| `GET /api/model`, `/api/producten`, `/api/weegschalen`, `/api/database` | Info |
| `GET /api/lab/*` | AI-lab (wat-als-scenario's) |
| `POST /api/bestelling/{bak}` | Medewerker bevestigt of past de bestelling van vandaag aan: `{"besteld_kg": 18.5, "reden": "weer"}`. Reden verplicht bij > 0,5 kg én > 10% afwijking; codes in `GET /api/bestelling` → `redenen` |
| `PUT /api/weegschalen/{bak}` | **Beheer.** Koppelen aan een product, naam, tarra, actief: `{"product_id": 3}` (enkel meegestuurde velden veranderen; `null` = ontkoppelen) |
| `POST /api/producten` | **Beheer.** Nieuw product (naam, stukgewicht, capaciteit, optioneel kassacode) |
| `GET /api/wijzigingen` | Logboek van alle beheerwijzigingen |

Schrijfroutes vragen `Content-Type: application/json`, komen enkel van het dashboard zelf (CSRF-bescherming)
en zijn hoogstens 8 KB. Beheerroutes vragen daarnaast de header `X-GramIQ-Beheer` met de beheerderscode.

## Installatie in productie (winkel-pc)

Voorwaarden: Docker + Docker Compose, een vaste IP-adres of DNS-naam (bv. `gramiq.winkel.lan`).

```bash
cd real_data_prototype/GramIQ_RealData
cp deploy/.env.voorbeeld deploy/.env                     # wachtwoorden invullen
sh deploy/maak_certificaten.sh gramiq.winkel.lan 192.168.10.5
sh deploy/maak_mqtt_gebruikers.sh 01 02 03 04            # toont de wachtwoorden eenmalig
#   -> backend-wachtwoord in deploy/.env, weegschaal-wachtwoorden + ca.crt in de firmware
mkdir -p deploy/kassadata && cp <kassa-export>.csv deploy/kassadata/annex2.csv
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env up -d --build
curl -k https://gramiq.winkel.lan/api/health            # {"status":"ok",...}
```

Daarna: de root-CA van Caddy installeren op de tablets (HTTPS zonder waarschuwing), de
belastingstest draaien, en één keer back-up + herstel testen ([SUPPORT_ONDERHOUD.md](SUPPORT_ONDERHOUD.md)).

> De productiebestanden in `deploy/` zijn geschreven en de onderdelen apart getest (TLS-broker,
> productiemodus, certificaatscript), maar het Docker-image is nog niet gebouwd: Docker draaide niet in de
> ontwikkelomgeving. Bouwen en testen op de winkel-pc staat in de planning (week 4).

**Zonder Docker** (Windows-dienst): Python 3.12, `pip install -r deploy/requirements-prod.txt`,
Mosquitto voor Windows met `deploy/mosquitto/`, en de backend als dienst met NSSM:
`python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-server-header` in `backend/`, met
dezelfde omgevingsvariabelen. Een reverse proxy (Caddy voor Windows) zorgt voor HTTPS.

## Koppeling met de kassa

Het bestelmodel en de bestel-evaluatie (AI-Ops) hebben de verkochte kg per product per dag nodig.
Nu komt dat uit de Kaggle-dataset (`ai/echte_data.py`). In productie is er één koppelpunt:

- `ai/echte_data.transacties()`: leest `annex2.csv` uit `GRAMIQ_DATA` (kolommen *Date, Time, Item Code,
  Quantity Sold (kilo), Unit Selling Price, Sale or Return, Discount*). De kassa-export van Lidl BI wordt
  elke nacht in dat formaat in `deploy/kassadata/` gezet (zonder klantkaartgegevens, zie AVG).
- `backend/main.verkocht_kg()` gebruikt dezelfde bron voor de evaluatie van de bestelling.

## Ontwikkelen

```bash
python start.py                              # demo met simulator (installeert alles in .venv)
cd real_data_prototype/GramIQ_RealData
python -m pytest                             # tests
cd frontend && npm install && npm run dev    # dashboard met hot reload op :3000
```

Regels: elke wijziging via een pull request met groene CI; een bewuste wijziging aan de AI-uitvoer
krijgt een nieuwe momentopname (`python -m pytest --nieuwe-snapshot`) met uitleg in de commit;
nooit geheimen in git.

## Hertrainen

```bash
cd real_data_prototype/GramIQ_RealData/ai
pip install -r requirements.txt              # scikit-learn, enkel nodig om te trainen
python genereer_dataset.py && python train_model.py     # leeg-model
python bestelmodel.py                                   # bestelmodel
python draagbaar_model.py --controleer                  # exporteer naar JSON + vergelijk met scikit-learn
cd .. && python -m pytest                               # regressie + kwaliteitsdrempels = go/no-go
```
