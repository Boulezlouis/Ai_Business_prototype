# GramIQ – Projectdocumentatie

**Slimme weegschalen onder groentebakken, met AI die voorspelt wanneer een bak leeg raakt en hoeveel er besteld moet worden.**

| | |
|---|---|
| Versie | 1.1 (backend `1.0.0-mvp`) |
| Datum | 18 december 2026 |
| Status | Werkend prototype op echte verkoopdata, klaargemaakt voor een pilot in één filiaal |
| Doelgroep | Docenten, opdrachtgever, nieuwe teamleden en ontwikkelaars |
| Code | `real_data_prototype/GramIQ_RealData/` (huidige versie), `start.py` (opstarten) |

Dit document geeft in één geheel een overzicht van het project: welk probleem GramIQ oplost, hoe het systeem
in elkaar zit, hoe de twee AI-modellen werken en hoe goed ze zijn, en hoe je alles opstart, test en verder
ontwikkelt. Hoofdstuk 14 is een korte technische naslag voor ontwikkelaars. De andere documenten in de
repo staan in [hoofdstuk 15](#15-overzicht-van-de-documentatie).

---

## Inhoud

1. [Samenvatting](#1-samenvatting)
2. [Probleem en oplossing](#2-probleem-en-oplossing)
3. [Architectuur](#3-architectuur)
4. [De data](#4-de-data)
5. [Onderdelen van het systeem](#5-onderdelen-van-het-systeem)
6. [AI 1: wanneer is de bak leeg?](#6-ai-1-wanneer-is-de-bak-leeg)
7. [AI 2: hoeveel moet er besteld worden?](#7-ai-2-hoeveel-moet-er-besteld-worden)
8. [Draagbare modellen](#8-draagbare-modellen)
9. [Installeren en gebruiken](#9-installeren-en-gebruiken)
10. [Kwaliteit en testen](#10-kwaliteit-en-testen)
11. [Van prototype naar productie](#11-van-prototype-naar-productie)
12. [Beperkingen en volgende stappen](#12-beperkingen-en-volgende-stappen)
13. [Projectstructuur](#13-projectstructuur)
14. [Technische naslag](#14-technische-naslag)
15. [Overzicht van de documentatie](#15-overzicht-van-de-documentatie)
16. [Woordenlijst](#16-woordenlijst)

---

## 1. Samenvatting

In een supermarkt ziet niemand op tijd dat een groentebak bijna leeg is. Personeel vult bij op gevoel,
klanten vinden soms een lege bak, en de dagelijkse bestelling bij de groothandel is een schatting.

**GramIQ** plaatst een weegschaal onder elke groentebak. Elke tien seconden stuurt die het gewicht naar
een computer in de winkel. Daar filtert een backend de ruis weg, slaat alles op en laat twee AI-modellen rekenen:

| | Vraag | Resultaat op een testperiode die de AI nooit zag (jan–jun 2023) |
|---|---|---|
| **AI 1** | Wanneer is deze bak leeg als niemand bijvult? | Bij een bak onder 25%: gemiddeld **50 min** fout, tegenover **81 min** voor de simpele berekening *gewicht ÷ verbruik* (39% minder fout). Het echte moment valt in **84%** van de gevallen binnen de getoonde marge. |
| **AI 2** | Hoeveel kg moet de winkel vandaag bestellen? | Gemiddeld **4,7 kg** fout per product per dag, tegenover **6,6 kg** voor *zelfde dag vorige week*. De voorgestelde bestelling volstond op **78%** van de dagen. |

Een dashboard toont de medewerkers per bak het gewicht, een status (in orde, binnenkort bijvullen, nu
bijvullen, leeg), het voorspelde moment waarop de bak leeg is en het bestelvoorstel van de dag.

De klanten in het prototype komen uit **878.503 echte verkopen** van een supermarkt (Kaggle-dataset, juli 2020 –
juni 2023). De weegschalen zelf zijn nog gesimuleerd: een realistisch model zet elke echte aankoop om in de
metingen die een weegschaal zou doen. Alles start met één commando: `python start.py`.

---

## 2. Probleem en oplossing

### 2.1 Het probleem

| Probleem | Gevolg |
|---|---|
| Lege of bijna lege bakken worden te laat opgemerkt | Gemiste verkoop, ontevreden klanten, een minder verzorgde afdeling |
| Bijvullen gebeurt op gevoel of op vaste rondes | Personeel loopt onnodig, of komt net te laat tijdens een piek |
| De bestelling bij de groothandel is een schatting | Te veel bestellen geeft bederf en afval, te weinig geeft lege bakken |
| Er is geen zicht op het verloop doorheen de dag | Moeilijk om piekuren of verspilling te analyseren |

### 2.2 De oplossing

1. **Meten**: een weegschaal (load cell) onder elke bak meet continu het gewicht.
2. **Verzamelen**: de metingen gaan via MQTT, een licht berichtenprotocol voor sensoren, naar de winkel-pc.
3. **Begrijpen**: de backend filtert ruis (een hand in de bak, iemand die leunt), herkent bijvullingen en
   berekent het verbruik.
4. **Voorspellen**: AI 1 voorspelt wanneer elke bak leeg is; AI 2 stelt elke ochtend de bestelling voor.
5. **Handelen**: het dashboard zegt welke bak eerst moet worden bijgevuld. Een medewerker bevestigt of past
   het bestelvoorstel aan. De AI beslist dus niets zelf (menselijk toezicht).

### 2.3 Wat het prototype aantoont

- De volledige keten werkt van begin tot eind: weegschaal → MQTT → backend → AI → database → dashboard.
- De AI is eerlijk getest op echte verkopen uit een periode die tijdens het trainen nooit gebruikt werd.
- De AI is beter dan de eenvoudige regels die een winkel vandaag zou gebruiken.
- Het systeem is klaargemaakt voor een pilot: beveiliging, tests, monitoring van de AI, back-ups en een
  installatie met Docker (zie [hoofdstuk 11](#11-van-prototype-naar-productie)).

---

## 3. Architectuur

### 3.1 Overzicht

```mermaid
flowchart LR
    S["Simulator<br/>echte verkopen als<br/>weegschaalmetingen"] -- "MQTT<br/>gramiq/weegschaal/NN" --> M(("MQTT-broker<br/>Mosquitto of<br/>mini-broker"))
    W["Echte weegschaal<br/>(later)"] -. MQTT/TLS .-> M
    M --> B
    subgraph B["Backend (FastAPI, één proces)"]
        V["Invoercontrole"] --> F["Ruisfilter en<br/>features"]
        F --> AI1["AI 1<br/>leeg om …"]
        F --> DB[("SQLite")]
        AI2["AI 2<br/>bestelvoorstel"] --> DB
        AI1 --> DB
        O["AI-Ops<br/>kwaliteit bewaken"]
    end
    B -- "REST /api/*" --> D["Dashboard (React)<br/>Live winkel · AI-lab · Beheer"]
```

### 3.2 Componenten

| Component | Technologie | Rol |
|---|---|---|
| **Weegschaal** | Load cell + microcontroller (nu gesimuleerd) | Stuurt elke 10 s het brutogewicht van de bak |
| **Simulator** | Python | Speelt echte verkopen af als metingen van vier weegschalen |
| **MQTT-broker** | Mosquitto (productie) of `mqtt_broker.py` (demo) | Verdeelt de berichten van de weegschalen naar de backend |
| **Backend** | Python, FastAPI, uvicorn, pandas, numpy | Ontvangt, controleert en filtert metingen, voorspelt, bewaart, biedt de API aan en serveert het dashboard |
| **Database** | SQLite (WAL-modus) | Metingen, voorspellingen, bestellingen, AI-Ops-evaluaties, logboek |
| **AI-modellen** | scikit-learn Gradient Boosting, uitgevoerd als JSON met numpy | AI 1 (leeg om) en AI 2 (bestelvoorstel) |
| **Dashboard** | React + Vite | Live overzicht, AI-lab en beheerpagina |
| **Opstartscript** | `start.py` | Installeert alles en start de volledige keten met één commando |
| **3D-demo** | HTML + three.js (`docs/`) | Speelt een verkoopdag af in een 3D-winkel, met en zonder GramIQ, en als spel |

### 3.3 De reis van één meting

Wat er gebeurt met één bericht van weegschaal 01:

1. De weegschaal publiceert op topic `gramiq/weegschaal/01`:
   `{"bak_id": "01", "gewicht_gram": 5234.5, "timestamp": "2023-06-01 14:03:20"}`
2. De broker controleert de login en of deze weegschaal op dit topic mag schrijven, en geeft het bericht door.
3. **Invoercontrole** (`backend/validatie.py`): is het geldige JSON, kleiner dan 2 KB, met een geldig
   bak-nummer dat overeenkomt met het topic, een getal als gewicht binnen de grenzen en een geldig tijdstip?
   Zo niet, dan wordt het bericht geweigerd en de reden geteld. Een slecht bericht kan de backend nooit doen crashen.
4. **Koppeling**: aan welk product is weegschaal 01 gekoppeld? Een onbekende weegschaal wordt automatisch
   geregistreerd en wacht tot een beheerder er een product aan koppelt.
5. **Tarra**: het gewicht van de lege bak wordt afgetrokken.
6. **Ruisfilter**: de mediaan van de laatste 7 metingen. Korte pieken (een hand in de bak, iemand die leunt)
   verdwijnen zo.
7. **Per minuut**: de daling per minuut wordt het verbruik (dalingen onder 50 g gelden als ruis). Een stijging
   van minstens 1 kg én minstens 10% van de capaciteit (het grootste van de twee) is een **bijvulling**.
8. **Features en voorspelling**: eenmaal per minuut berekent de backend 20 kenmerken en laat AI 1 voorspellen
   binnen hoeveel open minuten de bak leeg is, met een marge.
9. **Status**: op basis van % vol en de voorspelling (zie [5.4](#54-dashboard)).
10. **Opslag**: meting en voorspelling gaan naar SQLite via een aparte schrijfthread, zodat de verwerking nooit
    op de schijf hoeft te wachten.
11. **AI-Ops**: de voorspelling wordt bewaard om later te vergelijken met wat er echt gebeurde.
12. Het dashboard vraagt elke seconde `GET /api/bakken` op en toont het resultaat.

---

## 4. De data

### 4.1 Bron

**Supermarket Sales Data** (Kaggle, <https://www.kaggle.com/datasets/yapwh1208/supermarket-sales-data>):
de groenteafdeling van één supermarkt, 1 juli 2020 tot 30 juni 2023, 251 producten in 6 categorieën.

| Bestand | Inhoud |
|---|---|
| `annex1.csv` | Productcode, naam en categorie |
| `annex2.csv` | **Elke verkoop** (878.503): datum, tijdstip, product, kg, verkoopprijs per kg, verkoop of retour, korting |
| `annex3.csv` | Groothandelsprijs per product per dag |
| `annex4.csv` | Verliespercentage (bederf) per product |

De ruwe download staat in `real_data_prototype/archive (1)/`. De code leest hem via `ai/echte_data.py`;
een andere map kiezen kan met de omgevingsvariabele `GRAMIQ_DATA`.

Opvallend in de data: de winkel is elke dag open van ongeveer 9u tot 22u, met pieken rond 10–11u en 16–18u en
ongeveer 40% meer verkoop in het weekend. Een klant koopt meestal 0,3 tot 0,7 kg (mediaan 0,44 kg).

### 4.2 De vier bakken

| Bak | Product | Gem. verkoop per dag | Verlies | Stukgewicht (aanname) | Volle bak (aanname) |
|---|---|---|---|---|---|
| 01 | Broccoli | 25,6 kg | 9,3% | 400 g | 15 kg |
| 02 | Lotuswortel | 25,7 kg | 5,5% | 450 g | 15 kg |
| 03 | Aubergine | 13,3 kg | 6,1% | 250 g | 10 kg |
| 04 | Groene paprika | 32,8 kg | 5,7% | 60 g | 12 kg |

Het zijn losse groenten die per kg verkocht worden en bijna elke dag in de verkoop zijn. Stukgewicht en
capaciteit staan niet in de data; ze zijn aangenomen in `ai/weegschaal_model.py` → `PRODUCTEN`.

### 4.3 Wat is echt en wat is gesimuleerd?

| Echt (uit de data) | Gesimuleerd of aangenomen |
|---|---|
| Tijdstip en gewicht van elke aankoop | De klant staat 2–15 min vóór het afrekenen aan de bak |
| Op welke dagen een product verkocht werd | Het product wordt stuk per stuk uit de bak genomen |
| Groothandelsprijs en verlies | Sensorruis (±1,5 g), temperatuurdrift, een hand in de bak, iemand die leunt, gemiste metingen |
| Drukte per uur, weekdag en seizoen | Personeel dat bijvult (om 8u30 en wanneer de bak onder 12–30% zakt) |
| | Grootte van de bak en gewicht per stuk |

### 4.4 Eerlijk testen: drie periodes

| Periode | Maanden | Gebruik |
|---|---|---|
| Training | juli 2020 – juni 2022 | De AI leert hieruit |
| Validatie | juli – december 2022 | Instellen van de foutmarge (AI 1) en vergelijken van varianten |
| **Test** | **januari – juni 2023** | **Eindcijfers.** Deze maanden ziet de AI nooit tijdens het trainen |

De simulator speelt standaard een week vanaf 1 juni 2023 af, dus ook in de demo voorspelt de AI over dagen
die hij nooit gezien heeft. Ook het vraagprofiel (zie 6.3) is enkel uit de trainingsperiode berekend.

---

## 5. Onderdelen van het systeem

Alle code van de huidige versie staat in `real_data_prototype/GramIQ_RealData/`. Elk Python-bestand begint
met een docstring die uitlegt wat het doet en waarom.

### 5.1 Weegschaalmodel en simulator

**`ai/weegschaal_model.py`** beschrijft hoe een echte weegschaal zich gedraagt. Een eerdere versie stuurde
elke kassatransactie door als één grote gewichtssprong; zo werkt een weegschaal niet. Het model simuleert:

- elke 10 s het absolute nettogewicht van de bak;
- klanten die producten stuk per stuk wegnemen, met enkele seconden tussen elke greep;
- tijdelijk méér gewicht terwijl een hand op de bak drukt, en af en toe iemand die leunt;
- sensorruis, een trage temperatuurdrift en af en toe een gemiste meting;
- personeel dat stapsgewijs bijvult, soms pas als de bak al even leeg is.

Hetzelfde model wordt gebruikt voor de live demo (**`simulator/simulator.py`**) en om trainingsdata te maken
(**`ai/genereer_dataset.py`**). Zo leert de AI op precies het soort signaal dat hij later live ziet.

Opties van de simulator: `--start "2023-03-11 08:30"`, `--dagen 3`, `--snelheid 300` (1 echte seconde =
300 seconden in de winkel), `--stil`, `--geen-mqtt` (enkel printen), `--tls`.

### 5.2 MQTT-broker

| | Demo | Productie |
|---|---|---|
| Broker | `mqtt_broker.py`: mini-broker in pure Python, enkel bereikbaar vanaf de eigen computer | Mosquitto (`deploy/mosquitto/`) |
| Poort | 1883 | 8883 met TLS |
| Login | Willekeurige wachtwoorden, bij elke start opnieuw gemaakt door `start.py` | Eigen wachtwoord per weegschaal (`deploy/maak_mqtt_gebruikers.sh`) |
| Rechten | `backend` leest `gramiq/weegschaal/+`; elke weegschaal schrijft enkel op haar eigen topic | Zelfde regels via een ACL-bestand |

Draait er al een broker op poort 1883, dan gebruikt `start.py` die.

### 5.3 Backend

**Technologie**: FastAPI met uvicorn, één proces. De MQTT-client draait in een eigen thread.

| Bestand | Verantwoordelijkheid |
|---|---|
| `backend/main.py` | MQTT-client, verwerking van metingen, voorspellen, alle API-routes, serveert het dashboard |
| `backend/validatie.py` | Regels voor een geldig weegschaalbericht |
| `backend/database.py` | SQLite-schema, schrijfthread, back-up, bewaartermijn, integriteitscontrole |
| `backend/aiops.py` | Live evaluatie van de voorspellingen, alarmen |
| `backend/beveiliging.py` | Login, rate limit, beveiligingsheaders, `/docs` uit in productie |
| `backend/config.py` | Alle instellingen via omgevingsvariabelen; demo- of productiemodus |
| `ai/features.py` | Ruisfilter en features, **gedeeld** door training en backend |

**Database** (`data/gramiq.db`):

| Tabel | Inhoud |
|---|---|
| `producten` | Wat er in een bak ligt: stukgewicht, capaciteit |
| `weegschalen` | Elke fysieke weegschaal, gekoppeld aan één product, met eigen tarra |
| `metingen` | Elke meting: ruw en gefilterd gewicht, % vol, geschat aantal stuks |
| `voorspellingen` | Eén voorspelling per weegschaal per minuut |
| `bestellingen` | Wat een medewerker bevestigde, naast het AI-voorstel en een eventuele reden |
| `ai_evaluaties`, `bestel_evaluaties` | AI-Ops: voorspelling naast de echte uitkomst |
| `geweigerde_berichten` | Aantal geweigerde MQTT-berichten per reden (nooit de inhoud) |
| `wijzigingen` | Logboek van elke wijziging aan producten en weegschalen |

Er staan geen persoonsgegevens in de database: een weegschaal meet groenten, geen mensen.

**Waarom SQLite?** Het zit standaard in Python, vraagt geen aparte databaseserver op de winkel-pc en is één
bestand dat eenvoudig te back-uppen is. Dankzij de WAL-modus kan de backend tegelijk schrijven en lezen.

**Belangrijkste API-routes** (volledige lijst: [productie/TECHNISCH.md](../productie/TECHNISCH.md#api),
interactief op http://127.0.0.1:8000/docs in demomodus):

| Route | Doel |
|---|---|
| `GET /api/bakken` | Huidige toestand en voorspelling per bak |
| `GET /api/historiek/{bak}?uren=4` | Gewicht en voorspelling per minuut, voor de grafiek |
| `GET /api/bestelling` · `POST /api/bestelling/{bak}` | Bestelvoorstel van vandaag · bevestigen of aanpassen |
| `GET /api/lab/leeg`, `/api/lab/bestelling` | AI-lab: zelf scenario's doorrekenen |
| `GET /api/aiops` | Kwaliteit van de AI, datakwaliteit, alarmen |
| `GET /api/status`, `/api/health` | Status van modellen en MQTT; health check voor monitoring |
| `PUT /api/weegschalen/{bak}`, `POST /api/producten` | Beheer: weegschaal koppelen, product toevoegen |

Zijn de AI-modellen niet beschikbaar, dan valt de backend terug op de simpele berekening
*gewicht ÷ verbruik*, en meldt `/api/status` dat.

### 5.4 Dashboard

React-applicatie (`frontend/`). De gebouwde versie (`frontend/dist/`) zit in de repository en wordt door de
backend zelf geserveerd op http://127.0.0.1:8000, dus Node.js is niet nodig om het te gebruiken.

| Tabblad | Inhoud |
|---|---|
| **Live winkel** | Een kaart per bak (gewicht, % vol, geschat aantal stuks, verbruik, *leeg om* met marge, status), een grafiek van de laatste 4 uur, het bestelvoorstel van de dag met bevestigen of aanpassen, en een paneel *Kwaliteit van de AI* |
| **AI-lab** | Zelf waarden invullen (bak, gewicht, uur, dag, drukte) en zien wat AI 1 voorspelt naast de simpele berekening; het bestelvoorstel bekijken voor elk van de 57 producten op elke dag van 2020–2023, naast de echte verkoop |
| **Beheer** | Weegschalen aan een product koppelen, producten toevoegen, logboek. Vraagt een aparte beheerderscode als die ingesteld is |

**Statusregels per bak** (`bepaal_status` in `backend/main.py`):

| Status | Kleur | Wanneer |
|---|---|---|
| In orde | groen | Geen van de regels hieronder |
| Binnenkort bijvullen | oranje | Leeg binnen 45 min, of minder dan 25% vol |
| Nu bijvullen! | rood | Leeg binnen 15 min, of minder dan 10% vol |
| LEEG | donkerrood | Minder dan 3% vol |

Een uitleg van elk getal op het dashboard staat in
[UITLEG_DASHBOARD.md](../real_data_prototype/GramIQ_RealData/UITLEG_DASHBOARD.md); een handleiding voor de
medewerkers in [productie/GEBRUIKERSHANDLEIDING.md](../productie/GEBRUIKERSHANDLEIDING.md).

### 5.5 Opstartscript (`start.py`)

`start.py` in de hoofdmap zet de volledige keten op, zodat enkel Python 3.10+ nodig is (geen Docker, geen Node.js):

1. maakt een eigen Python-omgeving `.venv` en installeert de pakketten uit `requirements.txt` (enkel de eerste keer);
2. controleert of het dashboard gebouwd is, en bouwt het opnieuw als de broncode veranderde en Node.js aanwezig is;
3. gebruikt een draaiende MQTT-broker, of start de ingebouwde mini-broker;
4. start de backend met de twee AI-modellen en de database;
5. start de simulator met echte verkopen van juni 2023;
6. opent de browser op http://127.0.0.1:8000 (een andere poort als 8000 bezet is).

`start.bat` (Windows) en `start.sh` (macOS/Linux) roepen enkel `start.py` aan. De opties staan in
[9.1](#91-snel-starten).

### 5.6 3D-demo (`docs/`)

Een losstaande webpagina (`docs/index.html`, online via GitHub Pages) die een echte verkoopdag afspeelt in een
3D-winkel, twee keer tegelijk: één winkel met GramIQ en één zonder. Met **Speel zelf** word je de
medewerker en vul je zelf de bakken bij, om te vergelijken met de AI. Er is niets voor te installeren.
Zie [docs/README.md](../docs/README.md).

---

## 6. AI 1: wanneer is de bak leeg?

### 6.1 De vraag

> Binnen hoeveel **open minuten** is deze bak leeg als niemand bijvult?

Er wordt in openingsminuten geteld (9u–22u): een bak die om 21u30 nog 3 kg bevat, raakt vandaag niet leeg
maar morgen in de loop van de ochtend. Het dashboard rekent het antwoord om naar een kloktijd (*leeg om 14:20*)
met een marge (*tussen 13:55 en 14:50*).

### 6.2 Het label

Voor elk moment in de trainingsdata is het juiste antwoord exact te berekenen, omdat we de echte toekomstige
verkopen kennen: tel vanaf dat moment de echte aankopen op tot de huidige inhoud op is. Elke 5 minuten
gesimuleerde tijd wordt zo een voorbeeld gemaakt (features + label), over drie jaar en vier bakken.
Voorspellingen worden afgekapt op 600 minuten.

### 6.3 De features (20)

De features worden berekend door `ai/features.py`, **dezelfde code** bij het trainen en live in de backend.
Zo ziet het model in productie exact wat het tijdens de training zag.

| Groep | Features | Betekenis |
|---|---|---|
| Product | `product_code`, `stuk_gewicht` | Welke bak, en hoe groot één stuk is |
| Inhoud | `gewicht`, `pct_vol`, `stuks` | Gefilterd gewicht, % van een volle bak, geschat aantal stuks |
| Recent verbruik | `verbruik_10`, `_30`, `_60`, `_120`, `verbruik_vandaag` | Gram per minuut over de laatste 10, 30, 60, 120 min en sinds opening |
| Tijd | `uur`, `weekdag`, `min_tot_sluiting`, `min_sinds_bijvulling` | Waar in de dag en de week we zitten |
| Simpele berekening | `baseline_min` | Gewicht ÷ verbruik van het laatste uur; het model mag dit als vertrekpunt gebruiken |
| Vraagprofiel | `verwacht_60`, `verwacht_120`, `verwacht_rest_vandaag`, `drukte`, `profiel_min` | Wat er normaal verkocht wordt in de komende uren, hoe druk het vandaag is in vergelijking met normaal, en wanneer de bak leeg zou zijn bij een normaal verloop |

Het **vraagprofiel** (`data/vraagprofiel.json`) geeft per product en per weekdag hoeveel er gemiddeld per minuut
verkocht wordt. Zo weet het model dat er om 17u een piek komt, iets wat de simpele berekening niet kan weten.
`drukte` = het echte verbruik van vandaag gedeeld door wat het profiel verwachtte (1 = een gewone dag).

### 6.4 Het model

- **Algoritme**: Gradient Boosting (`HistGradientBoostingRegressor` van scikit-learn). Een reeks kleine
  beslisbomen die elk de fouten van de vorige corrigeren. Goed in tabeldata, snel, en kan omgaan met
  ontbrekende waarden.
- **Foutmarge**: op de validatieperiode wordt per voorspellingsbereik (0–10, 10–20, 20–40, 40–80, 80–160 en
  meer dan 160 min) gemeten hoe ver de echte waarde afwijkt (10e en 90e percentiel van *echt ÷ voorspeld*).
  Die factoren geven de marge rond elke nieuwe voorspelling. Bedoeling: in 80% van de gevallen valt het echte
  moment erbinnen.
- **Bestanden**: `ai/train_model.py` → `ai/model_leeg.joblib`, `ai/model_leeg.json` en `ai/model_rapport.json`.
- De AI heeft minstens 10 minuten metingen nodig; daarvoor toont het dashboard *Nog te weinig data*.

### 6.5 Resultaten

Testperiode januari – juni 2023 (110.437 voorbeelden, nooit gezien tijdens het trainen):

| Maatstaf | AI | Simpele berekening (gewicht ÷ verbruik) |
|---|---|---|
| Gemiddelde fout, alle momenten | 80 min | 123 min |
| Gemiddelde fout als de bak **< 25% vol** is | **50 min** | 81 min |
| Echte moment binnen de foutmarge | 84% | – |

De belangrijkste maatstaf is de fout bij een bak onder 25%: dat is het moment waarop een medewerker beslist om
bij te vullen. Daar maakt de AI 39% minder fout.

**Kalibratie**: kloppen de voorspellingen gemiddeld?

| Als de AI zegt… | …is de bak echt leeg na (mediaan) | De helft van de gevallen ligt tussen |
|---|---|---|
| 0–30 min | 24 min | 11 – 43 min |
| 30–60 min | 51 min | 33 – 80 min |
| 60–120 min | 102 min | 70 – 149 min |

### 6.6 Hoe de cijfers te lezen

*50 minuten fout* klinkt veel, maar het gaat om voorspellingen tot uren vooruit, en echte klanten komen in
golven: soms koopt één klant 5 kg in één keer. Dat is niet te voorspellen. Een vorige versie van het project,
op verzonnen kassadata, haalde 15 minuten; die cijfers waren mooier maar niet realistisch. De huidige cijfers
zijn eerlijk gemeten op echte verkopen, en de AI is goed gekalibreerd: de marge is betrouwbaar en de
voorspellingen zitten gemiddeld juist.

---

## 7. AI 2: hoeveel moet er besteld worden?

### 7.1 De vraag

> Hoeveel kg van dit product moet de winkel vandaag bij de groothandel bestellen?

De groothandel levert 's ochtends vroeg; de bestelling gebeurt rond 3–4u. Op dat moment kennen we alle
verkopen tot en met gisteren en de inkoopprijs van vandaag. Meer gebruikt het model niet.

### 7.2 Het model

- **Algoritme**: Gradient Boosting, één model voor de **57 producten** met minstens 300 verkoopdagen (meer
  producten geven het model meer voorbeelden om patronen uit te leren).
- **Twee voorspellingen** per product per dag:
  - **verwacht** = de mediaan: de helft van de dagen wordt er meer verkocht, de helft minder;
  - **veilig** = het 80%-kwantiel: volstaat op ongeveer 80% van de dagen.
- **Bestelvoorstel** = veilig ÷ (1 − verliespercentage). Het verlies (bederf, afval) komt uit `annex4.csv`.
- **Kost** = bestelvoorstel × inkoopprijs van vandaag.
- Bestand: `ai/bestelmodel.py` → `ai/model_bestelling.joblib`, `.json` en `ai/bestel_rapport.json`.

**Voorbeeld (broccoli, 1 juni 2023)**: verwacht 11,5 kg, veilig 15,9 kg, verlies 9,3%
→ bestellen 15,9 ÷ (1 − 0,093) = **17,5 kg**.

**Waarom 80%?** Het is een afweging tussen een lege bak (te weinig besteld) en weggooien (te veel besteld).
De waarde is aan te passen via `KWANTIEL` in `ai/bestelmodel.py`.

### 7.3 De features (18)

| Groep | Features |
|---|---|
| Product | `categorie_code` |
| Kalender | `weekdag`, `maand`, `dag_van_maand` |
| Recente verkoop | `lag1` (gisteren), `lag2` (eergisteren), `lag7` (zelfde dag vorige week) |
| Gemiddelden | `gem7`, `gem14`, `gem28`, `std7`, `zelfde_weekdag_gem4` |
| Beschikbaarheid | `aangeboden_7` (dagen in de verkoop vorige week), `dagen_sinds_verkoop` |
| Prijs en promotie | `korting_gem7`, `verkoopprijs_lag1`, `inkoopprijs`, `inkoopprijs_rel28` |

### 7.4 Resultaten

Testperiode januari – juni 2023 (nooit gezien tijdens het trainen):

| | Gem. fout AI | Zelfde dag vorige week | Gem. laatste 7 dagen | Bestelling volstond |
|---|---|---|---|---|
| **Alle 57 producten** | **4,7 kg** | 6,6 kg | 5,5 kg | 78% van de dagen |
| Broccoli | 4,9 kg | 7,8 kg | 6,4 kg | 82% |
| Lotuswortel | 4,8 kg | 6,7 kg | 5,9 kg | 81% |
| Aubergine | 4,4 kg | 6,3 kg | 5,7 kg | 74% |
| Groene paprika | 6,7 kg | 10,9 kg | 9,0 kg | 82% |

De AI is voor elk van de vier producten beter dan beide eenvoudige regels.

### 7.5 Menselijk toezicht

Het bestelvoorstel is een advies. In het dashboard bevestigt een medewerker de bestelling of past ze aan. Wijkt
de bestelling meer dan 0,5 kg én meer dan 10% af van het voorstel, dan is een reden verplicht, gekozen uit een
vaste lijst (bv. *feestdag, actie of evenement*, *weer*, *nog voorraad in het magazijn*). Een vaste lijst in plaats
van vrije tekst voorkomt dat er persoonsgegevens in terechtkomen en maakt de redenen bruikbaar om het model te
verbeteren. AI-Ops volgt hoe vaak het voorstel aangepast wordt.

---

## 8. Draagbare modellen

Een `.joblib`-bestand laadt enkel met dezelfde versie van scikit-learn als waarmee getraind werd (hier 1.5.1).
Wie het project op een andere computer opent, zou dan *AI-model niet geladen* krijgen.

Daarom zet `ai/draagbaar_model.py` de beslisbomen om naar gewone JSON (`model_leeg.json`,
`model_bestelling.json`) en voert ze zelf uit met enkel numpy. De voorspellingen zijn exact gelijk aan die van
scikit-learn (controle: `python draagbaar_model.py --controleer`). De backend gebruikt de JSON-versie, waardoor
scikit-learn enkel nodig is om opnieuw te trainen. De train-scripts schrijven de JSON automatisch mee weg.

---

## 9. Installeren en gebruiken

### 9.1 Snel starten

Vereiste: **Python 3.10 of nieuwer** (op Windows *Add python.exe to PATH* aanvinken).

| Windows | macOS / Linux | Overal |
|---|---|---|
| dubbelklik op `start.bat` | `./start.sh` | `python start.py` |

De eerste keer duurt de installatie enkele minuten. Daarna opent http://127.0.0.1:8000. Stoppen: <kbd>Ctrl</kbd>+<kbd>C</kbd>.

| Optie | Effect |
|---|---|
| `--snelheid 180` | 1 seconde = 3 minuten in de winkel (standaard 60) |
| `--start "2023-01-20 08:30"` | Een andere dag afspelen (juli 2020 – juni 2023) |
| `--dagen 3` | Aantal dagen dat de simulator afspeelt (standaard 7) |
| `--schoon` | Beginnen met een lege database |
| `--geen-simulator` | Enkel broker en backend, bv. om echte weegschalen aan te sluiten |
| `--login gebruiker:wachtwoord`, `--beheercode …` | Zoals in productie: aanmeldpagina en beheerderscode |
| `--poort`, `--mqtt-poort` | Andere poorten |
| `--bouw` | Het dashboard altijd opnieuw bouwen (Node.js nodig) |
| `--opnieuw` | `.venv` opnieuw aanmaken |
| `--installeer` | Enkel installeren, niets starten |

### 9.2 Handmatig opstarten

Zo draait het op de winkel-pc, in aparte terminals, vanuit `real_data_prototype/GramIQ_RealData/`:

```bash
docker-compose up -d                          # MQTT-broker (Mosquitto), of: python mqtt_broker.py
cd backend && uvicorn main:app --reload       # backend + dashboard op :8000
cd simulator && python simulator.py           # simulator
cd frontend && npm install && npm run dev     # optioneel: dashboard met live herladen op :3000
```

### 9.3 De AI opnieuw trainen

De getrainde modellen zitten al in `ai/`. Opnieuw trainen is enkel nodig na een wijziging aan de data of de features.

```bash
cd real_data_prototype/GramIQ_RealData/ai
pip install -r requirements.txt     # scikit-learn, enkel nodig om te trainen
python genereer_dataset.py          # ±9 min: 3 jaar weegschaalmetingen + vraagprofiel
python train_model.py               # ±1 min: AI 1
python bestelmodel.py               # ±7 min: AI 2
python draagbaar_model.py --controleer
cd .. && python -m pytest           # regressie- en kwaliteitstests
```

### 9.4 Problemen oplossen

| Wat je ziet | Oplossing |
|---|---|
| *Python is niet gevonden* | Python 3.10+ installeren via python.org en *Add to PATH* aanvinken |
| Installeren mislukt | Internetverbinding controleren; `python start.py --opnieuw` |
| Dashboard blijft op *Wachten op metingen* | De simulator heeft enkele seconden nodig om de week voor te bereiden |
| Je ziet tomaten, appels of bananen | Dan draait de oude versie (v2). De huidige versie toont broccoli, lotuswortel, aubergine en groene paprika in 2023 |
| `permission denied: ./start.sh` | `sh start.sh` of eenmalig `chmod +x start.sh` |

---

## 10. Kwaliteit en testen

| Soort test | Waar | Wat |
|---|---|---|
| Functioneel en security | `tests/test_validatie.py`, `test_beveiliging.py`, `test_login.py`, `test_mqtt_broker.py` | Invoercontrole, login, rate limit, headers, rechten op de broker |
| Menselijk toezicht en beheer | `tests/test_toezicht_beheer.py` | Bestelling bevestigen, redenen, beheerderscode, logboek |
| Regressie | `tests/test_regressie.py` + `regressie_snapshot.json` | De AI-uitvoer verandert niet onbedoeld, en het model blijft beter dan de simpele regel |
| AI-Ops en onderhoud | `tests/test_aiops.py`, `test_onderhoud.py` | Evaluatie van voorspellingen, alarmen, back-up en bewaartermijn (herstel wordt nog niet automatisch getest) |
| Performantie | `tests/test_performance.py`, `belastingstest.py` | Verwerkingssnelheid en belasting met veel weegschalen |

```bash
cd real_data_prototype/GramIQ_RealData
python -m pytest                    # alle tests behalve de performantietests (170)
python -m pytest -m performance     # performantietests (9)
```

Bij elke push draait GitHub Actions (`.github/workflows/tests.yml`) de tests, de performantietests, een
kwetsbaarheidsscan van de pakketten (pip-audit, npm audit) en een statische securityscan (bandit). Een rode
build betekent: niet uitrollen. Het volledige testplan staat in [productie/TESTPLAN.md](../productie/TESTPLAN.md).

---

## 11. Van prototype naar productie

Het prototype is klaargemaakt voor een pilot in één filiaal. Kort samengevat:

| Domein | Wat er klaar is |
|---|---|
| **Beveiliging** | MQTT met login, TLS en rechten per weegschaal; strikte invoercontrole; login op dashboard en API; rate limit; beveiligingsheaders; productiemodus die weigert te starten als een instelling onveilig is |
| **Infrastructuur** | Docker Compose voor de winkel-pc (`deploy/`): Mosquitto, backend, Caddy voor HTTPS en een nachtelijke back-up |
| **AI-Ops** | Elke voorspelling wordt achteraf getoetst aan wat er echt gebeurde; waarschuwing of alarm bij te grote fout, te veel geweigerde berichten of een stille weegschaal; weekrapport |
| **Onderhoud** | `ops/onderhoud.py`: back-up, herstel, opruimen volgens bewaartermijn, integriteitscontrole, AI-Ops-rapport |
| **Regelgeving** | Analyse van AVG en AI Act, menselijk toezicht op de bestelling, geen persoonsgegevens |
| **Organisatie** | SLA, RACI, incidentprocedure, gebruikershandleiding, acceptatietest |

Wat nog moet gebeuren vóór de livegang (echte weegschalen kiezen en kalibreren, hertrainen op eigen
kassadata, pentest, opleiding, …) staat met de go/no-go-criteria in [productie/README.md](../productie/README.md).

---

## 12. Beperkingen en volgende stappen

### 12.1 Beperkingen

- **De weegschalen zijn gesimuleerd.** Het gedrag is realistisch gemodelleerd, maar nog niet getoetst aan echte hardware.
- **Eén supermarkt, één land.** De modellen zijn getraind op een Chinese supermarkt (prijzen in yuan). Voor een
  ander filiaal moet opnieuw getraind worden op eigen kassadata.
- **Aangenomen productgegevens.** Stukgewicht en capaciteit van een bak staan niet in de data.
- **Feestdagen en promoties** zitten niet expliciet in de modellen; drukke uitzonderingsdagen zijn de bekende zwakte.
- **Geen restvoorraad** in het bestelvoorstel: het model gaat ervan uit dat elke dag met een lege voorraad begint.
- **Klant pakt vóór het afrekenen.** De weegschaal ziet een aankoop 2–15 minuten vroeger dan de kassa; in de
  simulatie is dat een aanname.

### 12.2 Volgende stappen

1. Testopstelling met 2–3 echte weegschalen; kalibratie en firmware volgens het contract in
   [productie/TECHNISCH.md](../productie/TECHNISCH.md#firmware-contract-weegschaal--backend).
2. Koppeling met de echte kassa-export en hertrainen op eigen data.
3. Feestdagen, promoties en restvoorraad toevoegen aan het bestelmodel.
4. Pilot in één filiaal, met acceptatietest door de medewerkers.
5. Later: meldingen op gsm of smartwatch, vergelijking tussen winkels, verschil tussen verkocht en verdwenen
   gewicht (verspilling of diefstal).

---

## 13. Projectstructuur

```text
Ai_Business_prototype/
├── start.py · start.bat · start.sh     Alles installeren en opstarten
├── requirements.txt                    Pakketten voor de demo (zonder scikit-learn)
├── README.md                           Startpunt: proberen, opstarten, testen
├── documentatie/                       Dit document
├── productie/                          Dossier POC → MVP (test, infra, SLA, AVG, AI Act, …)
├── docs/                               3D-demo en spel (GitHub Pages)
├── presentatie/                        Video's, demoscript en materiaal practicum 1
├── .github/workflows/tests.yml         CI: tests en kwetsbaarheidsscans
├── GramIQ_Project_v2_Met_Dashboard/    Vorige versie, op verzonnen kassadata
└── real_data_prototype/
    ├── archive (1)/                    Ruwe Kaggle-dataset (annex1–4)
    └── GramIQ_RealData/                HUIDIGE VERSIE
        ├── ai/                         Data inlezen, weegschaalmodel, features, training, modellen
        ├── backend/                    FastAPI, validatie, database, AI-Ops, beveiliging, config
        ├── frontend/                   React-dashboard (src/) en gebouwde versie (dist/)
        ├── simulator/                  Echte verkopen als weegschaalmetingen over MQTT
        ├── mqtt_broker.py              Mini-broker voor de demo
        ├── ops/onderhoud.py            Back-up, herstel, opruimen, rapport
        ├── deploy/                     Docker, Mosquitto, Caddy, scripts voor de winkel-pc
        ├── tests/                      Geautomatiseerde tests
        ├── data/                       Dataset, vraagprofiel, database, logs
        ├── README.md                   Technische uitleg van deze versie
        └── UITLEG_DASHBOARD.md         Elk getal op het dashboard uitgelegd
```

### 13.1 Versies

| Versie | Map | Verschil |
|---|---|---|
| v2 | `GramIQ_Project_v2_Met_Dashboard/` | Eerste volledige keten met dashboard; klanten uit verzonnen kassadata (tomaten, appels, bananen); alleen AI 1 |
| Echte data | `real_data_prototype/GramIQ_RealData/` | Klanten uit 878.503 echte verkopen, vraagprofiel, AI 2 (bestelvoorstel), AI-lab, draagbare modellen |
| MVP | idem | Beveiliging, AI-Ops, menselijk toezicht, beheer, tests, CI en productie-opstelling |

---

## 14. Technische naslag

Het minimum dat een ontwikkelaar nodig heeft om de code te begrijpen, op te starten en aan te passen. Paden
zonder map ervoor zijn relatief tegenover `real_data_prototype/GramIQ_RealData/`.

### 14.1 Processen en poorten

| Proces | Gestart door | Poort | Rol |
|---|---|---|---|
| `start.py` | jij | – | Installeert alles in `.venv`, start de drie processen hieronder en stopt ze samen |
| `mqtt_broker.py` | `start.py`, enkel als er nog geen broker draait | 1883 (enkel `127.0.0.1` en `::1`) | Mini-broker in Python met login en rechten |
| Backend (`uvicorn main:app` in `backend/`) | `start.py` | 8000 (bezet: eerste vrije poort tot 20 hoger) | MQTT-client, verwerking, AI, SQLite, REST-API, serveert `frontend/dist` |
| `simulator/simulator.py` | `start.py` (niet met `--geen-simulator`) | – | Speelt echte verkopen af als metingen van vier weegschalen |
| Vite (`npm run dev` in `frontend/`) | jij, enkel om te ontwikkelen | 3000 | Dashboard met hot reload; `/api` gaat naar poort 8000 |

In productie draaien Mosquitto (MQTT over TLS, poort 8883), de backend en Caddy (HTTPS, poort 443) in Docker.
De backend heeft naast uvicorn een MQTT-thread, een AI-Ops-thread (elke 60 s) en één schrijfthread voor de
database.

### 14.2 MQTT-contract (weegschaal naar backend)

| | |
|---|---|
| Topic | `gramiq/weegschaal/NN` (NN = 1 tot 3 cijfers); de backend abonneert op `gramiq/weegschaal/+` |
| Bericht | UTF-8 JSON, hoogstens 2.048 bytes, bv. `{"bak_id": "01", "gewicht_gram": 11572.0, "timestamp": "2023-06-01 10:53:54"}` |
| `bak_id` | 1 tot 3 cijfers, aangevuld tot 2 (`7` → `07`), gelijk aan het nummer in het topic |
| `gewicht_gram` | getal tussen −1.000 en 100.000; de backend trekt de tarra af |
| `timestamp` | `JJJJ-MM-DD UU:MM:SS`; met tijdcontrole (standaard aan in productie) hoogstens 5 min vooruit en 1 dag oud |
| Rechten | `backend` mag enkel lezen, `weegschaal-NN` mag enkel op zijn eigen topic publiceren |

Andere velden worden genegeerd. Geweigerde berichten worden per reden geteld in `GET /api/aiops`.

### 14.3 Backend-modules

| Bestand | Verantwoordelijkheid |
|---|---|
| `backend/main.py` | Opstarten, MQTT-client, verwerking van metingen (tarra, mediaanfilter over 7 metingen, verbruik, features, voorspelling, status), bestelvoorstel, AI-lab, alle routes |
| `backend/config.py` | Instellingen uit omgevingsvariabelen; in productiemodus weigert de backend te starten als iets onveilig is |
| `backend/beveiliging.py` | Rate limit, CSRF-controle, login (sessiecookie), beveiligingsheaders, docs uit, beheerderscode |
| `backend/validatie.py` | Regels voor een geldig weegschaalbericht |
| `backend/aiops.py` | Voorspellingen achteraf toetsen, alarmen, webhook |
| `backend/database.py` | SQLite met een schrijfthread, back-up, bewaartermijn |
| `ai/` | Data inlezen, weegschaalmodel, features (gedeeld met de backend), training, draagbare JSON-modellen |
| `ops/onderhoud.py` | Back-up, herstel, opruimen, controle, weekrapport |

### 14.4 Configuratie

De belangrijkste omgevingsvariabelen (`backend/config.py`):

| Variabele | Standaard | Betekenis | In productie |
|---|---|---|---|
| `GRAMIQ_MODUS` | `demo` | `demo` of `productie` | `productie` |
| `GRAMIQ_DASHBOARD_GEBRUIKER` / `_WACHTWOORD` | leeg (geen login) | Login van het filiaal | verplicht, wachtwoord minstens 12 tekens |
| `GRAMIQ_BEHEER_WACHTWOORD` | leeg | Beheerderscode (header `X-GramIQ-Beheer`) | minstens 12 tekens; leeg = beheer uit |
| `GRAMIQ_DOCS` | aan in demo | `/docs` tonen | moet uit |
| `GRAMIQ_TIJDCONTROLE` | uit in demo | Tijdstip van een meting controleren | standaard aan |
| `GRAMIQ_RATE_LIMIT` | `1200` | Verzoeken per minuut per IP-adres | – |
| `GRAMIQ_ALARM_WEBHOOK` | leeg | URL voor AI-Ops-alarmen | moet `https://` zijn |
| `MQTT_HOST`, `MQTT_POORT` | `localhost`, 1883 (8883 met TLS) | Broker | – |
| `MQTT_GEBRUIKER` / `MQTT_WACHTWOORD` | leeg | Login bij de broker | verplicht |
| `MQTT_TLS`, `MQTT_CA` | uit in demo, leeg | Versleuteld verbinden | TLS moet aan |
| `GRAMIQ_DB`, `GRAMIQ_LOG_MAP`, `GRAMIQ_DATA` | `data/gramiq.db`, `data/logs`, niet gezet | Database, logs, map met de kassadata | – |

### 14.5 API

In de demo op `http://127.0.0.1:8000`; met docs aan staat de interactieve documentatie op `/docs`.
"Login" geldt enkel als er een login ingesteld is. Schrijfverzoeken moeten JSON zijn, hoogstens 8 KB, en van
het dashboard zelf komen.

| Methode en pad | Doel | Toegang |
|---|---|---|
| `GET /api/health` | Werkt alles? (monitoring) | open |
| `GET /api/sessie`, `POST /api/login`, `POST /api/logout` | Aanmelden en afmelden (sessiecookie) | open |
| `GET /api/status` | Versie, modus, modellen, MQTT, simulatietijd | login |
| `GET /api/bakken` | Huidige toestand en voorspelling per bak | login |
| `GET /api/historiek/{bak_id}`, `GET /api/metingen/{bak_id}` | Gewicht en voorspelling per minuut, ruwe metingen | login |
| `GET /api/bestelling` | Bestelvoorstel van vandaag per bak | login |
| `POST /api/bestelling/{bak_id}` | Medewerker bevestigt of past de bestelling aan | login |
| `GET /api/lab/leeg`, `/api/lab/producten`, `/api/lab/bestelling` | AI-lab | login |
| `GET /api/aiops` | Kwaliteit van de AI, datakwaliteit, alarmen | login |
| `GET /api/weegschalen`, `GET /api/producten`, `GET /api/wijzigingen` | Weegschalen, producten, logboek | login |
| `PUT /api/weegschalen/{bak_id}`, `POST /api/producten` | Weegschaal koppelen, product toevoegen | login + beheerderscode |
| `GET /api/model`, `GET /api/database` | Info over het model en de database | login |

### 14.6 Database

SQLite (`data/gramiq.db`), in WAL-modus zodat de API kan lezen terwijl de schrijfthread schrijft.

| Tabel | Inhoud |
|---|---|
| `producten` | Naam, stukgewicht, capaciteit, code voor het model en de kassa |
| `weegschalen` | Bak-nummer, gekoppeld product, tarra, actief |
| `metingen` | Ruw en gefilterd gewicht, % vol, stuks, per meting |
| `voorspellingen` | Minuten tot leeg, *leeg om*, methode, verbruik |
| `ai_evaluaties`, `bestel_evaluaties` | Voorspellingen achteraf vergeleken met de werkelijkheid (AI-Ops) |
| `geweigerde_berichten` | Ongeldige MQTT-berichten met reden |
| `bestellingen` | Bevestigde of aangepaste bestellingen van de medewerker |
| `wijzigingen` | Logboek van beheerwijzigingen |
| `schema_info` | Schemaversie |

### 14.7 AI-modellen hertrainen

Enkel nodig na een wijziging aan de data, de producten, de features of de modelinstellingen:

```bash
cd real_data_prototype/GramIQ_RealData/ai
pip install -r requirements.txt          # scikit-learn, enkel nodig om te trainen
python genereer_dataset.py               # trainingsdata + data/vraagprofiel.json
python train_model.py                    # AI 1 -> ai/model_leeg.joblib + .json + model_rapport.json
python bestelmodel.py                    # AI 2 -> ai/model_bestelling.joblib + .json + bestel_rapport.json
python draagbaar_model.py --controleer   # JSON-modellen vergelijken met scikit-learn
cd .. && python -m pytest                # regressie + kwaliteitsdrempels
```

De backend gebruikt enkel de `.json`-versies; de `.joblib`-bestanden laden alleen met scikit-learn 1.5.1.
Na een bewuste wijziging aan de AI-uitvoer maak je een nieuwe momentopname met `python -m pytest --nieuwe-snapshot`.

### 14.8 Dashboard

React 18 en Vite in `frontend/`; grafieken met recharts. `start.py` bouwt `frontend/dist` opnieuw als de broncode
veranderde en Node.js aanwezig is; de backend serveert die map.

| Bestand | Inhoud |
|---|---|
| `src/App.jsx` | Kiest tussen aanmeldpagina en dashboard; statusbalk en tabblad *Live winkel* (bakken, grafiek, bestelvoorstel, kwaliteit van de AI) |
| `src/Login.jsx` | Aanmeldpagina |
| `src/AiLab.jsx` | Tabblad *AI-lab*: wanneer is de bak leeg, hoeveel bestellen |
| `src/Beheer.jsx` | Tabblad *Beheer*: weegschalen koppelen, producten toevoegen, logboek |
| `src/schrijf.js` | Schrijfverzoeken naar de API als JSON, met de beheerderscode als die gegeven is |

### 14.9 Opties van `start.py`

| Optie | Standaard | Uitleg |
|---|---|---|
| `--snelheid` | `60` | 1 seconde = zoveel seconden in de winkel |
| `--start` | `2023-06-01 08:30` | Starttijd van de simulator (2020-07-01 tot 2023-06-30) |
| `--dagen` | `7` | Hoeveel dagen de simulator afspeelt |
| `--poort`, `--mqtt-poort` | `8000`, `1883` | Poorten van het dashboard en de broker |
| `--schoon` | uit | Met een lege database beginnen |
| `--geen-simulator`, `--geen-browser` | uit | Enkel broker en backend; geen browser openen |
| `--bouw` | uit | Dashboard altijd opnieuw bouwen (Node.js nodig) |
| `--login GEBRUIKER:WACHTWOORD`, `--beheercode` | geen | Login en beheerderscode zoals in productie |
| `--opnieuw`, `--installeer` | uit | `.venv` opnieuw aanmaken; enkel installeren |

### 14.10 Installatie op de winkel-pc en onderhoud

```bash
cd real_data_prototype/GramIQ_RealData
cp deploy/.env.voorbeeld deploy/.env                      # wachtwoorden en beheerderscode invullen
sh deploy/maak_certificaten.sh gramiq.winkel.lan 192.168.10.5
sh deploy/maak_mqtt_gebruikers.sh 01 02 03 04             # toont de wachtwoorden eenmalig
mkdir -p deploy/kassadata deploy/backups
cp <kassa-export>.csv deploy/kassadata/annex2.csv
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env up -d --build
curl -k https://gramiq.winkel.lan/api/health
```

Onderhoud met `ops/onderhoud.py`: `backup`, `opruimen`, `controle`, `rapport` (AI-Ops weekrapport) en
`herstel <bestand>` (eerst de backend stoppen). Het Docker-image is nog niet gebouwd en getest.

### 14.11 Tests en CI

| Soort | Bestanden | Tests |
|---|---|---|
| Security | `test_validatie.py`, `test_beveiliging.py`, `test_login.py`, `test_mqtt_broker.py` | 122 |
| Functioneel en security | `test_toezicht_beheer.py` | 31 |
| Regressie | `test_regressie.py` | 3 |
| AI-Ops en onderhoud | `test_aiops.py`, `test_onderhoud.py` | 14 |
| Performantie (`-m performance`) | `test_performance.py` | 9 |

`python -m pytest` draait de 170 gewone tests, `python -m pytest -m performance` de 9 performantietests.
Bij elke push draait GitHub Actions (`.github/workflows/tests.yml`) beide, plus `pip-audit`, `bandit`,
`npm audit` en een build van het dashboard.

### 14.12 Bekende beperkingen in de code

- **Deploy:** de Dockerfile zet `GRAMIQ_DATA=/data`, maar `docker-compose.prod.yml` koppelt de kassadata op
  `/data/kassa`. Daardoor wordt `annex2.csv` in de container niet gevonden en laadt het bestelmodel niet.
  Dit volgt uit de bestanden; in Docker is het niet getest.
- **Ontwikkelen:** met `npm run dev` geeft elke schrijfactie 403, omdat de Vite-proxy de herkomst verandert.
  Oplossing: `changeOrigin: false` in `frontend/vite.config.js`.
- **API:** `PUT /api/weegschalen/1` geeft 404; `/01` werkt wel (geen aanvulling tot twee cijfers).
- **CORS:** met login aan krijgt een CORS-preflight (`OPTIONS`) 401, dus `GRAMIQ_CORS_ORIGINS` werkt dan niet.
- **Herstel:** `ops/onderhoud.py herstel` met een pad dat niet bestaat, vervangt de database door een leeg
  bestand. De vorige staat dan nog in `gramiq.db.voor-herstel`.
- **Privacy:** de aanmeldpagina zegt dat niet bijgehouden wordt wie zich aanmeldt, maar de backend logt het
  IP-adres bij het aanmelden.

---

## 15. Overzicht van de documentatie

| Document | Voor wie | Inhoud |
|---|---|---|
| [README.md](../README.md) | Iedereen | Proberen, opstarten, wat je kan testen, problemen |
| **Dit document** | Iedereen | Volledig overzicht van het project, met een korte technische naslag (hoofdstuk 14) |
| [GramIQ_RealData/README.md](../real_data_prototype/GramIQ_RealData/README.md) | Ontwikkelaars | Dataset, opstarten per onderdeel, AI en API in detail |
| [UITLEG_DASHBOARD.md](../real_data_prototype/GramIQ_RealData/UITLEG_DASHBOARD.md) | Presentatie, demo | Wat elk onderdeel van het dashboard betekent |
| [docs/README.md](../docs/README.md) | Iedereen | De 3D-demo en het spel |
| [productie/README.md](../productie/README.md) | Opdrachtgever, IT | Stand van zaken POC → MVP, go/no-go-criteria |
| [productie/TECHNISCH.md](../productie/TECHNISCH.md) | Ontwikkelaars, IT | Architectuur, firmware-contract, configuratie, API, installatie |
| [productie/GEBRUIKERSHANDLEIDING.md](../productie/GEBRUIKERSHANDLEIDING.md) | Medewerkers | Het dashboard gebruiken in de winkel |
| [productie/TESTPLAN.md](../productie/TESTPLAN.md) · [ACCEPTATIETEST.md](../productie/ACCEPTATIETEST.md) | Team, opdrachtgever | Teststrategie en acceptatiescenario's |
| [productie/INFRASTRUCTUUR.md](../productie/INFRASTRUCTUUR.md) · [SLA.md](../productie/SLA.md) | IT, opdrachtgever | Hosting, schaal, kosten, beschikbaarheid |
| [productie/BEVEILIGING_PRIVACY_AVG.md](../productie/BEVEILIGING_PRIVACY_AVG.md) · [AI_ACT.md](../productie/AI_ACT.md) | DPO, juridisch | Beveiliging, privacy en AI-regelgeving |
| [productie/SUPPORT_ONDERHOUD.md](../productie/SUPPORT_ONDERHOUD.md) · [AIOPS.md](../productie/AIOPS.md) | Beheerder | RACI, incidenten, onderhoud, bewaking van de AI |

---

## 16. Woordenlijst

| Term | Betekenis |
|---|---|
| **Load cell** | Sensor in een weegschaal die gewicht omzet in een elektrisch signaal |
| **Tarra** | Gewicht van de lege bak, dat van de meting wordt afgetrokken |
| **MQTT** | Licht berichtenprotocol voor sensoren: apparaten publiceren op een *topic*, een *broker* verdeelt de berichten |
| **Broker** | Server die MQTT-berichten ontvangt en doorgeeft (Mosquitto of de mini-broker) |
| **Mediaanfilter** | Neemt de middelste waarde van de laatste metingen; haalt korte pieken weg zonder echte dalingen te vertragen |
| **Feature** | Een kenmerk dat het model als invoer krijgt, bv. het verbruik van het laatste halfuur |
| **Label** | Het juiste antwoord waarop het model getraind wordt |
| **Gradient Boosting** | Machine-learningmethode die veel kleine beslisbomen na elkaar bouwt, elk ter correctie van de vorige |
| **Kwantiel** | Het 80%-kwantiel is de waarde waaronder 80% van de uitkomsten valt |
| **MAE** | *Mean absolute error*: de gemiddelde afwijking tussen voorspelling en werkelijkheid |
| **Baseline** | Eenvoudige regel om de AI mee te vergelijken (bv. gewicht ÷ verbruik) |
| **Kalibratie** | Of de voorspellingen gemiddeld kloppen: als de AI *30–60 min* zegt, is de bak dan ook echt na zo'n 45 min leeg? |
| **Vraagprofiel** | Normale verkoop per minuut, per product en weekdag, berekend uit de trainingsperiode |
| **Drukte** | Verkoop van vandaag gedeeld door wat het vraagprofiel verwachtte (1 = normaal) |
| **AI-Ops** | Het bewaken van de kwaliteit van een AI-model nadat het in gebruik is genomen |
| **POC / MVP** | *Proof of concept* (toont dat het idee werkt) / *minimum viable product* (klaar voor een eerste echte gebruiker) |
| **WAL-modus** | Instelling van SQLite waardoor lezen en schrijven tegelijk kunnen |
