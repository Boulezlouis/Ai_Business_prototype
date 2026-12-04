# AI Act: in welk risiconiveau valt GramIQ, en wat moeten we dan doen?

## Conclusie

**GramIQ valt onder *minimaal risico*, zolang het voorraad voorspelt en geen mensen beoordeelt.**
Het voorspelt *wanneer een groentebak leeg is* en *hoeveel er besteld moet worden*. Er is geen
interactie met klanten, geen beslissing over personen, geen biometrie en geen gegenereerde inhoud.

| Risiconiveau (AI Act) | Voorbeelden | GramIQ? |
|---|---|---|
| Onaanvaardbaar (art. 5, verboden) | Social scoring, emotieherkenning op het werk, manipulatie | Nee |
| **Hoog risico** (art. 6 + bijlage III) | **Bijlage III, punt 4: werkgelegenheid**, o.a. AI om *prestaties en gedrag van werknemers te monitoren en te evalueren* of taken toe te wijzen op basis van gedrag | **Nee, en dat moet zo blijven** (zie grens hieronder) |
| Beperkt risico (art. 50, transparantie) | Chatbots, deepfakes, gegenereerde tekst | Nee: geen interactie met personen, geen gegenereerde inhoud |
| **Minimaal risico** | Voorraadvoorspelling, spamfilters, aanbevelingen | **Ja** |

## De grens: geen personeelsmonitoring

De weegschalen registreren wanneer een bak bijgevuld wordt. Koppel je dat aan het uurrooster, dan kan
je meten *hoe snel medewerker X bijvult*. Op dat moment wordt GramIQ een **hoog-risicosysteem**
(bijlage III, punt 4), met zware verplichtingen: risicobeheersysteem, technische documentatie,
logging, menselijk toezicht, conformiteitsbeoordeling, registratie in de EU-databank, en informatie
aan de werknemersvertegenwoordiging.

Daarom, als bewuste ontwerpkeuze (slide 8 en 9):

| Maatregel | Waar |
|---|---|
| GramIQ slaat niet op *wie* bijvult of bestelt; er is geen gebruikersaccount per medewerker | Database (`backend/database.py`): geen persoonsvelden; gedeelde filiaallogin; de reden bij een aangepaste bestelling is een keuze uit een vaste lijst, geen vrije tekst (er kan geen naam of opmerking over een collega in) |
| Enkel totalen per bak en per dag, geen rapporten per shift of per persoon | Dashboard en API |
| Geen koppeling met uurroosters of personeelssystemen | Architectuur ([TECHNISCH.md](TECHNISCH.md)) |
| Contractuele afspraak: de data wordt niet gebruikt om personeel te beoordelen | Gebruiksvoorwaarden pilot, getekend door de filiaalmanager |
| Werkdruk eerlijk opvolgen: GramIQ verdubbelt het aantal bijvulbeurten op drukke dagen (61 vs 31) | Bijvulplan afvlakken (fase 2, punt ⑧); werkdrukvraag in de acceptatietest |
| Wie de grens wil overschrijden, start eerst een nieuwe beoordeling (AI Act + DPIA) | Wijzigingsprocedure in [SUPPORT_ONDERHOUD.md](SUPPORT_ONDERHOUD.md) |

Acceptatietest scenario 11 controleert dat de filiaalmanager deze grens kent.

## Wat moet er bij minimaal risico toch gebeuren?

| Verplichting / goede praktijk | Status | Hoe |
|---|---|---|
| **AI-geletterdheid (art. 4)**, verplicht sinds 2 februari 2025 voor iedereen die AI inzet | Gepland | 30 minuten opleiding per medewerker: wat de AI kan en niet kan, waarom er een marge is, dat de AI drukke dagen onderschat, dat zij/hij altijd beslist. Ondersteund door de [gebruikershandleiding](GEBRUIKERSHANDLEIDING.md) |
| Menselijk toezicht (vrijwillig, maar verstandig) | ✅ | De AI geeft enkel voorstellen; een medewerker bevestigt of past elke bestelling aan in het dashboard (kolom *Jouw bestelling*, `POST /api/bestelling/{bak}`). Wijkt de medewerker meer dan 10% af, dan kiest die een reden uit een vaste lijst (feestdag/actie, weer, voorraad, levering, kwaliteit, ander). Voorstel en beslissing worden naast elkaar bewaard (tabel `bestellingen`), zonder te noteren *wie* besliste. Automatisch bestellen is bewust *won't* (slide 7 en 9) |
| Transparantie naar de gebruiker | ✅ | Het dashboard toont altijd de marge, de methode (AI of simpele regel) en de testcijfers; het paneel *Kwaliteit van de AI* toont de echte fout |
| Kwaliteit en robuustheid opvolgen | ✅ | AI-Ops ([AIOPS.md](AIOPS.md)), regressietests bij elk hertrainen; AI-Ops volgt ook hoe vaak medewerkers het voorstel aanpassen en waarom |
| Gegevensbeheer: bekende beperkingen | ✅ gedocumenteerd | Getraind op één Chinese supermarkt (2020–2023); kent geen feestdagen. Hertrainen op eigen kassadata vóór de livegang |
| Vrijwillige gedragscode (art. 95) | Optioneel | Kan aansluiten bij het AI-beleid van Lidl |
| Logging | ✅ | Voorspellingen per minuut bewaard (tabel `voorspellingen`), evaluaties in `ai_evaluaties` |

## Geen general-purpose AI

GramIQ gebruikt geen groot taalmodel of extern AI-model. Het zijn twee eigen Gradient Boosting-modellen
die lokaal draaien. De verplichtingen voor aanbieders van GPAI-modellen (hoofdstuk V) zijn dus niet van
toepassing, en er gaan geen bedrijfsgegevens naar externe AI-diensten.

## Herbeoordeling

Bij elke functionele wijziging die mensen raakt (personeel, klanten), en minstens één keer per jaar,
beoordelen de productowner en de DPO het risiconiveau opnieuw. Aanleiding kan ook een aanpassing van de
AI Act of de richtsnoeren van de Commissie zijn.
