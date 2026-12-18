<div align="center">

# ⚖️ GramIQ

**Een slimme weegschaal onder elke groentebak.**<br>
De winkel weet hoeveel er nog ligt, de AI voorspelt wanneer een bak leeg raakt en hoeveel er besteld moet worden.

[![Live demo](https://img.shields.io/badge/demo-online%20proberen-2F4BD8)](https://jonaskee.github.io/Ai_Business_prototype/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Echte data](https://img.shields.io/badge/data-878.503%20echte%20verkopen-24804F)](https://www.kaggle.com/datasets/yapwh1208/supermarket-sales-data)

[🎮 Meteen proberen](#proberen) · [🚀 Zelf opstarten](#opstarten) · [🧪 Wat je kan testen](#testen) · [📚 Documentatie](#documentatie) · [🛠️ Problemen?](#problemen)

</div>

---

<a id="proberen"></a>

## 🎮 Meteen proberen (niets installeren)

### **→ [jonaskee.github.io/Ai_Business_prototype](https://jonaskee.github.io/Ai_Business_prototype/)**

Een 3D-winkel speelt een echte verkoopdag af, twee keer tegelijk: één winkel met GramIQ en één zonder.
Klik op **🎮 Speel zelf** en word zelf de medewerker: vul de bakken op tijd bij (klikken of toetsen
<kbd>1</kbd>–<kbd>4</kbd>) en zie om 22u of je het beter deed dan de AI. Durf je het ook blind, zonder weegschaal?

Werkt in elke browser, ook op je gsm.

<a id="opstarten"></a>

## 🚀 Zelf opstarten (één klik)

Je hebt enkel **Python 3.10 of nieuwer** nodig ([download](https://www.python.org/downloads/); vink op Windows
*Add python.exe to PATH* aan). Docker en Node.js zijn **niet** nodig.

```bash
git clone https://github.com/Jonaskee/Ai_Business_prototype.git
cd Ai_Business_prototype
```

| Windows | macOS / Linux | Overal |
|---|---|---|
| dubbelklik op **`start.bat`** | `./start.sh` | `python start.py` |

De eerste keer installeert het script alles in een eigen map `.venv` (enkele minuten, afhankelijk van je
internet). Daarna start alles in een paar seconden en opent je browser **http://127.0.0.1:8000**.
Stoppen doe je met <kbd>Ctrl</kbd>+<kbd>C</kbd>.

> Geen git? Klik hierboven op **Code → Download ZIP**, pak het uit en dubbelklik op `start.bat`.

Wat `start.py` voor je opstart, precies zoals het in een winkel zou draaien:

```mermaid
flowchart LR
    S["🛒 Simulator<br/>echte verkopen van juni 2023<br/>als metingen van 4 weegschalen"] -- MQTT --> M(("MQTT-broker"))
    M -- MQTT --> B["⚙️ Backend<br/>FastAPI · ruisfilter · SQLite<br/>2 AI-modellen"]
    B -- REST --> D["📊 Dashboard<br/>live winkel + AI-lab"]
```

<details>
<summary><b>Handige opties</b></summary>

| Commando | Wat het doet |
|---|---|
| `python start.py --snelheid 180` | sneller: 1 seconde = 3 minuten in de winkel (standaard 60) |
| `python start.py --start "2023-01-20 08:30"` | de drukste dag van de testperiode afspelen (kan van juli 2020 tot juni 2023) |
| `python start.py --dagen 3` | hoeveel dagen de simulator afspeelt (standaard 7) |
| `python start.py --schoon` | met een lege database beginnen |
| `python start.py --login winkel:Groenten-2026! --beheercode Beheer-GramIQ-77` | zoals in productie: eerst aanmelden op het dashboard, plus een aparte code voor het tabblad ⚙️ Beheer |
| `python start.py --geen-simulator` | enkel broker + backend, bv. om echte weegschalen aan te sluiten |
| `python start.py --opnieuw` | `.venv` opnieuw aanmaken als er iets misging bij het installeren |
| `python start.py --help` | alle opties |

Draait er al een MQTT-broker op poort 1883 (bv. Mosquitto via `docker-compose up -d`), dan gebruikt
`start.py` die. Anders start het een ingebouwde mini-broker in Python.
</details>

<a id="testen"></a>

## 🧪 Wat je kan testen

| Waar | Wat je ziet | Probeer dit |
|---|---|---|
| **Dashboard → 📡 Live winkel** | Vier bakken met live gewicht, status en de AI-voorspelling *leeg om …* met foutmarge, plus het bestelvoorstel van de dag | Kijk hoe de bakken leeglopen en bijgevuld worden. Klik op een bak voor de grafiek. |
| **Dashboard → 🧪 AI-lab** · *Wanneer is de bak leeg?* | Jij vult in: bak, gewicht, uur, dag en hoe druk het is. De echte AI rekent meteen. | Gebruik de schuifjes, de voorbeelden of 🎲 *Verras me*. Vergelijk de AI met de simpele berekening. |
| **Dashboard → 🧪 AI-lab** · *Hoeveel bestellen?* | Bestelvoorstel voor elk van de 57 producten op elke dag van 2020–2023, naast wat er die dag echt verkocht werd | Kies 🧪 *Dag uit de testperiode*: die dagen heeft de AI nooit gezien. |
| **Dashboard → 📡 Live winkel** · *Bestelvoorstel* | Per bak het voorstel van de AI, dat een medewerker bevestigt of aanpast (met een reden bij een grote afwijking) | Pas een bestelling sterk aan en kijk welke redenen je kan kiezen. |
| **Dashboard → ⚙️ Beheer** | Weegschalen aan een product koppelen, producten toevoegen, logboek van alle wijzigingen | Start met `--beheercode` en koppel een weegschaal aan een ander product. |
| **Aanmeldpagina** | Met `--login` vraagt het dashboard eerst een login, zoals in het filiaal | Probeer eerst een fout wachtwoord, daarna het juiste. |
| **http://127.0.0.1:8000/docs** | De volledige API van de backend | Elke route uitproberen, rechtstreeks in je browser. |
| **[3D-demo](https://jonaskee.github.io/Ai_Business_prototype/)** | Met vs. zonder GramIQ, en het spel | Speel één dag met weegschalen en één dag blind. |

**Vijf minuten testen? Vier vragen:**

1. AI-lab: kies **⚠️ Bijna leeg** en schuif de drukte van 1× naar 3×. Hoeveel vroeger is de bak leeg?
2. Zet een bak op 25% om 10u en daarna om 21u30. Waarom zegt de AI de tweede keer *morgen*?
3. Bestel-lab: klik een paar keer op **🧪 Dag uit de testperiode**. Hoe vaak volstond de bestelling?
4. 3D-demo: kun jij met minder klanten met lege handen eindigen dan de AI?

## 🤖 De AI in cijfers

Twee modellen (Gradient Boosting), getraind op juli 2020 – juni 2022, afgesteld op juli – december 2022
en eerlijk getest op **januari – juni 2023**, een periode die de AI nooit gezien heeft.

| Model | Vraag | Resultaat op de testperiode |
|---|---|---|
| **AI 1** · `ai/model_leeg` | Wanneer is deze bak leeg als niemand bijvult? | Bij een bak onder 25%: gemiddeld **50 min** fout, tegenover 81 min voor *gewicht ÷ verbruik*. Het echte moment viel in 84% van de gevallen binnen de marge. |
| **AI 2** · `ai/model_bestelling` | Hoeveel kg moet de winkel vandaag bestellen? | Gemiddeld **4,7 kg** fout per product per dag, tegenover 6,6 kg voor *zelfde dag vorige week*. De bestelling volstond op 78% van de dagen. |

De klanten komen uit **878.503 echte verkopen** van een supermarkt ([Kaggle](https://www.kaggle.com/datasets/yapwh1208/supermarket-sales-data)).
De weegschalen zelf zijn nog gesimuleerd. Wat echt is en wat aangenomen staat in
[UITLEG_DASHBOARD.md](real_data_prototype/GramIQ_RealData/UITLEG_DASHBOARD.md).

## 📁 Wat zit waar

| Pad | Inhoud |
|---|---|
| `start.py` · `start.bat` · `start.sh` | Alles in één keer installeren en opstarten |
| [`real_data_prototype/GramIQ_RealData/`](real_data_prototype/GramIQ_RealData/README.md) | **Het prototype op echte data**: simulator, MQTT-broker, backend, AI en dashboard |
| [`documentatie/`](documentatie/GramIQ_Projectdocumentatie.md) | **Volledige projectdocumentatie** in één bestand: architectuur, data, beide AI-modellen, installatie, testen, beperkingen, en de technische naslag per onderdeel van de code |
| [`productie/`](productie/README.md) | Dossier van prototype naar pilot: testplan, infrastructuur, SLA, AVG, AI Act, handleiding, AI-Ops |
| [`docs/`](docs/README.md) | De 3D-demo en het spel (GitHub Pages) |
| `presentatie/` | Demovideo's en presentatiemateriaal (zie hieronder) |
| `GramIQ_Project_v2_Met_Dashboard/` | Vorige versie, met gesimuleerde kassadata |
| `real_data_prototype/archive (1)/` | De ruwe Kaggle-dataset (vier CSV-bestanden) |

## 🏭 Naar productie (MVP)

Het prototype is klaargemaakt voor een pilot in één echt filiaal: MQTT met login, TLS en rechten
per weegschaal, strikte invoercontrole, login op het dashboard, AI-Ops-monitoring, back-ups,
170 geautomatiseerde tests (+ performantie) en een Docker-opstelling voor de winkel-pc.
Alles staat in **[productie/](productie/README.md)**: testplan, infrastructuur en kosten, SLA,
beveiliging en AVG, AI Act, technische documentatie, gebruikershandleiding, RACI en AI-Ops.

```bash
cd real_data_prototype/GramIQ_RealData
python -m pytest                    # tests (na python start.py --installeer en pip install pytest httpx)
```

<a id="documentatie"></a>

## 📚 Documentatie

| Document | Voor wie | Inhoud |
|---|---|---|
| **[Projectdocumentatie](documentatie/GramIQ_Projectdocumentatie.md)** | Iedereen | Alles in één document: probleem en oplossing, architectuur, data, AI 1 en AI 2 in detail, installatie, testen, beperkingen, woordenlijst, en de technische naslag (backend, API, database, AI-modellen, dashboard, 3D-demo, opstarten, deploy, tests) |
| [GramIQ_RealData/README.md](real_data_prototype/GramIQ_RealData/README.md) | Ontwikkelaars | Dataset, elk onderdeel apart opstarten, AI trainen, API |
| [UITLEG_DASHBOARD.md](real_data_prototype/GramIQ_RealData/UITLEG_DASHBOARD.md) | Demo en presentatie | Wat elk getal op het dashboard betekent |
| [productie/](productie/README.md) | Opdrachtgever, IT, beheerder | Alles voor de pilot, met de go/no-go-criteria |
| [productie/GEBRUIKERSHANDLEIDING.md](productie/GEBRUIKERSHANDLEIDING.md) | Medewerkers | Het dashboard gebruiken in de winkel |

## 🎬 Presentatie

| Bestand | Inhoud |
|---|---|
| `presentatie/GramIQ_in_productie_met_muziek.mp4` | Demovideo van een werkdag in het pilotfiliaal: aanmelden, live bakken, bestelling bevestigen en aanpassen, AI-Ops, een nieuwe weegschaal koppelen (ook zonder muziek: `GramIQ_in_productie.mp4`) |
| `presentatie/maak_demo_video.py` | Maakt die video opnieuw (Playwright + Microsoft Edge, zie de uitleg bovenaan het script) |
| `presentatie/practicum1/` | Practicum 1: causale grafieken AS-IS en TO-BE (`.png`), uitlegvideo `GramIQ_uitleg_grafieken.mp4` en de spreektekst (`Spreektekst_practicum1.md`) |
| `GramIQ verbetervoorstel fase 2 (samengevoegd).pptx` | Het verbetervoorstel van fase 2 (pilot en planning) |

<a id="problemen"></a>

## 🛠️ Problemen?

| Wat je ziet | Oplossing |
|---|---|
| *Python is niet gevonden* | Installeer Python 3.10 of nieuwer via [python.org](https://www.python.org/downloads/) en vink *Add python.exe to PATH* aan. Start daarna opnieuw. |
| Het installeren mislukt | Controleer je internetverbinding en probeer `python start.py --opnieuw`. |
| *poort 8000 is bezet* | Geen probleem: `start.py` kiest zelf een vrije poort en toont het adres. |
| Het dashboard blijft op *Wachten op metingen* | De simulator heeft een paar seconden nodig om de week voor te bereiden. In het venster verschijnen dan regels met `simulator |`. |
| macOS/Linux: `permission denied: ./start.sh` | Gebruik `sh start.sh`, of eenmalig `chmod +x start.sh`. |
| Ubuntu/Debian: *Kon geen Python-omgeving aanmaken* | `sudo apt install python3-venv` en opnieuw starten. |

<details>
<summary><b>📋 Backlog (MoSCoW)</b></summary>

**Hardware en firmware**
- Weegschaal kalibreren: ruwe waarde omzetten naar gram (M)
- Firmware: gewicht elke X seconden uitlezen en versturen (M)
- WiFi-verbinding met automatisch herverbinden (M)
- Elke weegschaal een uniek ID geven, gekoppeld aan een bak/product (M)
- Tarra-functie: gewicht van de lege bak aftrekken (S)

**Communicatie en backend (winkel-PC)**
- MQTT-broker installeren op de PC (M)
- Backend-service die metingen ontvangt en opslaat (M)
- Database-structuur: weegschalen, producten, metingen (M)
- Gewicht omzetten naar “% vol” en “aantal stuks” per product (M)
- Data bufferen als de verbinding wegvalt (S)
- Ruis en uitschieters filteren, bv. iemand die op de bak leunt (S)

**Kassa-integratie**
- Verkoopdata importeren uit de kassa (CSV-export als eerste versie) (C)
- Verkocht en verdwenen gewicht vergelijken, verschil tonen (verspilling/diefstal) (C)

**Dashboard en meldingen**
- Overzicht van alle bakken met hun huidig niveau (M)
- Melding bij een laag niveau, met een instelbare drempel (M)
- Grafiek van het niveau doorheen de dag per product (S)
- Instellingenpagina: weegschaal koppelen aan product (S)
- Meldingen op gsm of smartwatch van het personeel (C)

**Analyse en AI**
- Rapport: piekuren en verkoop per product per dag (S)
- Voorspellen wanneer een bak leeg zal zijn (C)
- Voorspellen hoeveel er besteld moet worden (C)
- Cloud-sync en vergelijking tussen meerdere winkels (W)

**Algemeen**
- Git-repo en projectstructuur opzetten (M)
- Testen met 2–3 weegschalen in een testopstelling (M)
- Installatiehandleiding voor de winkel (S)
- ~~Beveiliging: MQTT met login, dashboard enkel lokaal bereikbaar (S)~~ gedaan, zie productie/ (login, TLS, ACL, invoercontrole)
</details>
