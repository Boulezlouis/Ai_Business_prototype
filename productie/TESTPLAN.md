# Testplan en testresultaten

Vier soorten testen, elk met een duidelijk doel, een eigenaar en een moment.
Alle geautomatiseerde testen staan in `real_data_prototype/GramIQ_RealData/tests/` en draaien
in CI (`.github/workflows/tests.yml`) bij elke push. Een rode build betekent: niet uitrollen.

```bash
cd real_data_prototype/GramIQ_RealData
python -m pytest                    # functioneel + security + regressie + AI-Ops + onderhoud (170 tests, ~20 s)
python -m pytest -m performance     # performantie (9 tests, ~1 min)
python tests/belastingstest.py      # belastingstest tegen een draaiende installatie
```

| Soort | Wat | Wanneer | Wie (RACI: R) |
|---|---|---|---|
| Security | Invoercontrole, login, MQTT-rechten, headers, datalekken, configuratie, kwetsbaarheden in afhankelijkheden | Elke commit (CI) + wekelijks scan + pentest vóór livegang | Ontwikkelteam; pentest: externe partij |
| Performantie | Verwerkingssnelheid, API-responstijd, databasegroei, belastingstest | Elke commit (CI) + belastingstest bij installatie | Ontwikkelteam, Lidl IT |
| Regressie | Zelfde invoer = zelfde AI-uitvoer, kwaliteitsdrempels, API-contract van het dashboard | Elke commit + verplicht bij elk hertrainen | Ontwikkelteam |
| Acceptatie (UAT) | Kunnen de medewerkers er echt mee werken? | Week 8 van de pilot | Medewerkers groente, filiaalmanager |

## 1. Securitytests

### 1.1 Geautomatiseerd (`test_validatie.py`, `test_beveiliging.py`, `test_mqtt_broker.py`, `test_onderhoud.py`)

| Bedreiging (zie BEVEILIGING) | Test | Resultaat |
|---|---|---|
| Vals of kapot gewicht laat de API crashen (bevinding testrapport fase 1) | 26 soorten ongeldige berichten: leeg, geen JSON, tekst, `NaN`, `Infinity`, `true`, negatief, 10⁹ g, te groot (>2 KB), SQL- en padinjectie in `bak_id`, ongeldig tijdstip, … | ✅ alle geweigerd met een reden; backend blijft antwoorden |
| Weegschaal stuurt in naam van een andere bak | topic `…/01` met `bak_id` 02; ACL: `weegschaal-01` publiceert op `…/02` | ✅ geweigerd (backend én broker) |
| Iemand op het winkelnetwerk stuurt berichten zonder login | MQTT-verbinding zonder of met fout wachtwoord | ✅ CONNACK 4 (geweigerd) |
| Weegschaal luistert andere weegschalen af | subscribe op `gramiq/#` | ✅ 0x80 (geweigerd) |
| Geheugen vol laten lopen met een reuzenpakket | CONNECT met opgegeven lengte van 2 MB | ✅ verbinding verbroken |
| Replay van oude berichten (productie) | bericht van een uur vóór het laatste | ✅ geweigerd (`tijdstip_achteruit`) |
| Schijf vol laten lopen met rommelberichten | 5.100 ongeldige berichten | ✅ hoogstens enkele auditrijen per minuut |
| Dashboard/API zonder login | 9 routes zonder of met fout wachtwoord, kapotte `Authorization`-headers | ✅ 401, nooit 500, geen pop-up |
| Aanmeldpagina (`test_login.py`) | fout wachtwoord, verzonnen/verlopen/te lang token, afmelden + gestolen cookie, session fixation, aanmelden vanaf een andere site, extra velden | ✅ cookie HttpOnly + SameSite=Strict (+ Secure in productie); na afmelden meteen ongeldig; 429 na 10 fouten |
| Brute force op het wachtwoord | rate limit per IP | ✅ 429 na de limiet, per IP |
| Clickjacking, XSS, MIME-sniffing, externe scripts | headers op elke route | ✅ CSP zonder externe bronnen, `X-Frame-Options: DENY`, `nosniff`, `no-referrer` |
| Andere website leest de API uit (CORS) | verzoek met vreemde `Origin` | ✅ geen `Access-Control-Allow-Origin` |
| Datalek: Windows-gebruikersnaam of pad in de API | `/api/status`, `/api/database`, `/api/health`, `/api/weegschalen` | ✅ geen paden of gebruikersnamen |
| Datalek: wachtwoorden in de API | MQTT-wachtwoord in `/api/status` | ✅ niet aanwezig |
| API-documentatie publiek | `/docs`, `/redoc`, `/openapi.json` in productie | ✅ 404 |
| Foute invoer op de API geeft een stacktrace | 14 foute parameters (`../`, SQL, NaN, negatief, te lang) | ✅ altijd 4xx |
| Onveilig opstarten in productie | geen login, kort wachtwoord, CORS `*`, geen TLS, `file://`-webhook, korte of hergebruikte beheerderscode | ✅ backend weigert te starten |
| Andere website bevestigt een bestelling via de browser van een medewerker (CSRF) | vreemde `Origin`, `Origin: null`, `Sec-Fetch-Site: cross-site`, HTML-formulier (form-data) | ✅ 403 / 415 |
| Medewerker of indringer met de filiaallogin koppelt weegschalen om | beheerroute zonder of met foute beheerderscode; productie zonder code | ✅ 403 (beheer uit in productie zonder code) |
| Brute force op de beheerderscode | 10 foute codes | ✅ daarna 429, ook met de juiste code |
| Mass assignment en foute invoer bij schrijven | onbekende velden (`id`, `ai_code`, `bak_id`), negatief, `NaN`, `Infinity`, tekst, `<script>`, SQL in de productnaam, vrije tekst als reden, > 8 KB | ✅ 422 / 413, nooit 500 (de `NaN`-test vond een crash: FastAPI stuurde de foute invoer terug in de foutmelding; nu eigen foutafhandeling zonder echo) |

### 1.2 Scans (in CI)

| Scan | Resultaat 4/12/2026 |
|---|---|
| `pip-audit` op `deploy/requirements-prod.txt` | ✅ geen gekende kwetsbaarheden |
| `bandit` (statische analyse Python) | ✅ geen problemen (2 bevindingen opgelost of gemotiveerd: webhook enkel `https://`; vaste tabelnamen) |
| `npm audit` (dashboard) | ✅ 0 kwetsbaarheden, na upgrade naar Vite 8 (vooraf: 1 hoog, 1 middel, enkel in de ontwikkelserver) |

### 1.3 Handmatig, vóór de livegang

- **End-to-end in productiemodus** (gedaan op 4/12/2026): broker met TLS en login, backend met `GRAMIQ_MODUS=productie`, simulator via TLS. Resultaat: 1.710 berichten versleuteld ontvangen, `/docs` geeft 404, de API zonder login geeft 401.
- **Pentest door een derde partij** in de pilotopstelling (nog te doen, week 4): winkelnetwerk, MQTT-poort 8883, dashboard via HTTPS, fysieke toegang tot een weegschaal (wachtwoord uitlezen uit de firmware?).
- **Hertest** van de bevindingen uit testrapport fase 1 door de oorspronkelijke testers.

## 2. Performantietests (`test_performance.py`, `belastingstest.py`)

De eisen volgen uit de [SLA](SLA.md). Gemeten op een gewone laptop (Windows 11, Python 3.11):

| Eis | Gemeten | |
|---|---|---|
| Verwerking ≥ 200 berichten/s (één winkel met 40 weegschalen = 4/s) | 1.580 tot 2.150 berichten/s, mét AI-voorspelling | ✅ ~400× reserve |
| Ongeldige berichten zijn goedkoop (aanval vertraagt niets) | 37.000 tot 70.000 per s | ✅ |
| API p95 < 200 ms (`/api/bakken`, `/status`, `/bestelling`, `/historiek`) | p95 6 tot 46 ms | ✅ |
| AI-lab p95 < 500 ms | p95 25 tot 32 ms | ✅ |
| Databasegroei < 300 MB per weegschaal per jaar | 124 bytes per meting = ~228 MB per weegschaal per jaar | ✅ (na het verwijderen van een dubbele index, eerst ~280 MB) |
| **Belastingstest live** (broker + backend als aparte processen): 40 weegschalen met 5× de normale frequentie + 10 dashboards, 30 s | API p95 98 ms, 0 fouten; MQTT 600 verstuurd, 600 aanvaard | ✅ |

**Bevindingen uit de performantietests (opgelost):**
1. De rate limit van 600 verzoeken per minuut was te laag: één open dashboard vraagt ~180 verzoeken per minuut, dus 4 tablets achter één IP-adres werden al geblokkeerd. Nu 1.200, en achter de reverse proxy krijgt elke tablet zijn eigen IP (`--proxy-headers`).
2. Elk geweigerd bericht schreef een rij in de audittabel: een aanvaller kon zo de schijf vullen. Nu wordt per minuut, reden en topic geteld.
3. Een dubbele index op `metingen` kostte 20% schijfruimte zonder snelheidswinst.

**Bij de installatie in het filiaal** draait Lidl IT de belastingstest opnieuw op de echte winkel-pc, met het echte aantal weegschalen en tablets.

## 3. Regressietests (`test_regressie.py`)

| Test | Doel |
|---|---|
| Momentopname van de AI-uitvoer (5 scenario's leeg-model, 4 bestelscenario's) | Een codewijziging mag de voorspellingen niet ongemerkt veranderen. Na een **bewuste** wijziging: `python -m pytest --nieuwe-snapshot` en de reden in de commit zetten. |
| Kwaliteitsdrempels | Het model moet beter blijven dan de simpele regel (leeg: 50 vs 81 min; bestelling: 4,7 vs 6,6 kg), dekking marge ≥ 75%, bestelling volstaat ≥ 70%. **Verplichte go/no-go bij elk hertrainen.** |
| API-contract | Velden die het dashboard gebruikt blijven bestaan. |
| Crash uit fase 1 | Na een fout bericht blijven `/api/bakken` en `/api/status` werken (`test_backend_crasht_nooit_op_fout_bericht`). |
| Bestaande E2E-tests website | 27/27 uit fase 1 (3D-demo), opnieuw draaien na elke wijziging aan `docs/`. |

## 4. Acceptatietest door de gebruiker (UAT, les 8)

Zie [ACCEPTATIETEST.md](ACCEPTATIETEST.md): scenario's, acceptatiecriteria en het aftekenformulier
voor week 8 van de pilot.

## 5. AI-Ops als test na de livegang

Testen stopt niet bij de livegang. [AIOPS.md](AIOPS.md) beschrijft hoe elke voorspelling achteraf
getoetst wordt aan wat er echt gebeurde. Een replay van de week van Chinees Nieuwjaar (16–22 januari
2023) gaf automatisch een **alarm** (bestelling volstond op 50% van de dagen, 26% van de voorspellingen
op een dag die dubbel zo druk was als normaal). De gewone week van juni bleef groen (86%).
