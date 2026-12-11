# Beveiliging, privacy en AVG (GDPR)

## 1. Wat beschermen we, en tegen wie?

| Bezit | Waarom belangrijk |
|---|---|
| Juistheid van de gewichten | Een vals gewicht geeft een fout bijvul- en bestelvoorstel (slide 3: *"iedereen kan valse gewichten sturen"*) |
| Beschikbaarheid van dashboard en bestelvoorstel | Zonder valt de afdeling terug op werken op zicht |
| Bedrijfsgegevens (verkoop, inkoopprijzen, marges) | Concurrentiegevoelig |
| Toegangsgegevens (wachtwoorden, certificaten) | Toegang tot al het bovenstaande |
| Gegevens die iets over medewerkers zeggen | Bijvultijden zijn te koppelen aan uurroosters (zie §4 en AI_ACT.md) |

### Dreigingsmodel (STRIDE) en maatregelen

| Dreiging | Voorbeeld | Maatregel (in de code) | Getest |
|---|---|---|---|
| **S**poofing | Iemand op het winkelnetwerk doet zich voor als weegschaal | MQTT-login per weegschaal (`deploy/maak_mqtt_gebruikers.sh`), TLS met eigen CA | ✅ login geweigerd zonder of met fout wachtwoord |
| **T**ampering | Valse of kapotte gewichten; een weegschaal die voor een andere bak spreekt; een andere website die via de browser van een medewerker een bestelling bevestigt of een weegschaal omkoppelt (CSRF) | Invoercontrole (`backend/validatie.py`); ACL: elke weegschaal enkel op haar eigen topic; topic en `bak_id` moeten overeenkomen; replaybescherming in productie. Schrijfroutes: enkel JSON, max. 8 KB, enkel vanaf het dashboard zelf (`Origin`/`Sec-Fetch-Site`), strikte schema's (onbekende velden geweigerd) | ✅ 26 soorten fout bericht + ACL + replay; CSRF, te grote en foute schrijfverzoeken |
| **R**epudiation | Niet te achterhalen wat er gebeurde | Logbestand (10 × 5 MB, roterend), auditlog van geweigerde berichten per minuut, mislukte logins en foute beheerderscodes gelogd; logboek van elke wijziging aan weegschalen en producten (tabel `wijzigingen`); elke bevestigde bestelling naast het voorstel | ✅ |
| **I**nformation disclosure | Gewichten afluisteren; databasepad met Windows-gebruikersnaam in de API; Google Fonts lekt IP-adressen | TLS op MQTT en HTTPS (Caddy); geen paden of wachtwoorden in antwoorden; `/docs` uit; Google Fonts verwijderd | ✅ |
| **D**enial of service | Reuzenpakketten, duizenden berichten, de API platleggen, de schijf vullen | Max. 64 KB per MQTT-pakket en 200 verbindingen; validatie vóór verwerking (> 37.000 rommelberichten/s); rate limit per IP; audit per minuut geteld | ✅ |
| **E**levation of privilege | Een gestolen weegschaal-wachtwoord gebruiken om alles te lezen; een medewerker die de configuratie wijzigt; de backend als root | Minimale rechten per MQTT-gebruiker; gescheiden rechten in het dashboard: de filiaallogin leest en bevestigt bestellingen, weegschalen koppelen en producten toevoegen vraagt de **beheerderscode** (`GRAMIQ_BEHEER_WACHTWOORD`, ≥ 12 tekens, anders dan de filiaallogin; zonder code is beheer in productie uit). Na 10 foute codes per minuut: 429. Container draait als gewone gebruiker, read-only, zonder Linux-capabilities | ✅ ACL + beheerderscode / ⚠️ container niet gebouwd in deze omgeving |

### Beveiligingsmaatregelen in één oogopslag

- **Fail closed:** met `GRAMIQ_MODUS=productie` weigert de backend te starten zonder login, met een wachtwoord korter dan 12 tekens, zonder TLS naar de broker, met CORS `*` of met `/docs` aan (`backend/config.py`).
- **Ook de demo** draait nu met login op de broker: `start.py` maakt bij elke start nieuwe willekeurige wachtwoorden.
- **HTTP:** aanmeldpagina met sessiecookie (HttpOnly, SameSite=Strict, Secure, 12 uur geldig, server-side ongeldig bij afmelden, nieuw token bij elke aanmelding; na 10 foute pogingen per minuut 429), HTTP Basic enkel nog voor scripts en monitoring (vergelijking in constante tijd), rate limit, Content-Security-Policy zonder externe bronnen, `X-Frame-Options: DENY`, `nosniff`, `no-referrer`, `Cache-Control: no-store` op de API, HSTS via Caddy, geen `Server`-header.
- **Afhankelijkheden:** vastgepinde versies (`deploy/requirements-prod.txt`), wekelijkse scan met `pip-audit`, `npm audit` en `bandit` in CI.
- **Geheimen:** nooit in git (`deploy/.gitignore`: `.env`, `certs/`, `wachtwoorden`); MQTT-wachtwoorden gehasht in Mosquitto; CA-sleutel offline bewaren.

### Restrisico's en wat er nog moet gebeuren

| Restrisico | Ernst | Actie | Wie |
|---|---|---|---|
| Firmware van de weegschalen: wachtwoord uit te lezen bij fysieke toegang | Middel | Flash-encryptie en secure boot op de ESP32; één wachtwoord per weegschaal (een gestolen wachtwoord geeft enkel toegang tot die ene bak) | Hardwareleverancier |
| Gedeelde login per filiaal (geen persoonlijke accounts) | Laag | Bewust gekozen: geen persoonsgegevens en geen opvolging per medewerker (AI Act). Bij uitrol: login via Lidl SSO (Entra ID) voor de reverse proxy | Lidl IT |
| Geen MFA | Laag | Dashboard is enkel bereikbaar op het winkelnetwerk; met SSO komt MFA mee | Lidl IT |
| Pentest nog niet uitgevoerd | Middel | Week 4, vóór de pilot | Externe partij |
| Productie-containers nog niet gebouwd en getest (Docker niet beschikbaar in de ontwikkelomgeving) | Middel | Bouwen en de belastingstest draaien op de winkel-pc | Lidl IT + GramIQ-team |

## 2. Privacy en AVG

### 2.1 Welke persoonsgegevens verwerkt GramIQ?

| Gegeven | Persoonsgegeven? | Waarom / maatregel |
|---|---|---|
| Gewichten van groentebakken | **Nee** op zich | Een weegschaal meet groenten, geen mensen. Geen camera's (slide 9) |
| Tijdstippen van bijvullen | **Mogelijk, indirect** | Te koppelen aan het uurrooster = te herleiden tot een medewerker. **Maatregel:** GramIQ slaat nooit op *wie* bijvult, koppelt niet met roosters, en de data wordt contractueel niet gebruikt om personeel te beoordelen (zie AI_ACT.md) |
| Kassatransacties (hertrainen) | **Nee**, mits zonder klantkaartnummer | De export bevat enkel tijdstip, product, hoeveelheid, prijs. **Maatregel:** Lidl BI levert de export zonder klantkaart- of betaalgegevens |
| Login dashboard | **Nee** | Eén gedeeld filiaalaccount, geen naam |
| IP-adressen in de toegangslog van Caddy | **Ja** (beperkt: interne adressen van winkeltoestellen) | Nodig voor beveiliging (gerechtvaardigd belang); 5 × 10 MB roterend, daarna automatisch weg |
| IP-adressen van bezoekers van de 3D-demo | Was **ja** (Google Fonts) | **Opgelost:** Google Fonts verwijderd |

### 2.2 AVG-principes

| Principe (art. 5) | Hoe |
|---|---|
| Rechtmatigheid | Gerechtvaardigd belang (voorraadbeheer) voor de technische logs; geen andere persoonsgegevens |
| Doelbinding | Enkel voorraad en bestellen. Gebruik voor personeelsbeoordeling is uitgesloten (afspraak + AI Act) |
| Minimale gegevensverwerking | Geen namen, geen camera's, geen klantgegevens; het auditlog bewaart enkel reden en topic, nooit de inhoud |
| Opslagbeperking | Bewaartermijn: metingen en voorspellingen 400 dagen (nodig om seizoenen te vergelijken bij hertrainen), daarna automatisch verwijderd door `ops/onderhoud.py opruimen`; logs roteren |
| Integriteit en vertrouwelijkheid | TLS, login, back-ups gecontroleerd op beschadiging, minimale rechten (§1) |
| Verantwoording | Dit document, het verwerkingsregister hieronder, de DPIA-screening |

### 2.3 DPIA-screening

Een volledige DPIA is verplicht bij een hoog risico, bv. *systematische monitoring van werknemers*.

| Criterium (EDPB-richtsnoeren) | Van toepassing? |
|---|---|
| Evaluatie of scoring van personen | Nee (uitgesloten) |
| Systematische monitoring | Nee, zolang bijvultijden niet aan personen gekoppeld worden |
| Gevoelige gegevens | Nee |
| Grootschalige verwerking van persoonsgegevens | Nee |
| Kwetsbare betrokkenen (werknemers) | Indirect: daarom de uitsluiting hierboven |
| Nieuwe technologie (AI) | Ja, maar zonder persoonsgegevens |

**Conclusie:** geen volledige DPIA nodig, **op voorwaarde** dat de data nooit gebruikt wordt om
medewerkers op te volgen. De DPO van Lidl tekent deze screening af vóór de pilot (go/no-go-criterium).
Verandert het gebruik (bv. personeelsplanning op basis van bijvultijden), dan eerst een volledige DPIA.

### 2.4 Verwerkingsregister (art. 30), ontwerp

| Veld | Invulling |
|---|---|
| Verwerkingsverantwoordelijke | Lidl (filiaal X) |
| Verwerker | GramIQ-team (beheer en hertrainen); verwerkersovereenkomst nodig als het team op afstand toegang heeft |
| Doel | Voorraadbeheer groenteafdeling: bijvul- en bestelvoorstellen |
| Categorieën betrokkenen | Medewerkers (indirect, enkel IP-adressen van toestellen in technische logs) |
| Categorieën gegevens | Technische logs (IP-adres, tijdstip) |
| Ontvangers | Geen derden |
| Doorgifte buiten de EU | Geen (alles lokaal; geen externe AI-diensten, slide 9) |
| Bewaartermijn | Logs: rotatie (enkele weken); metingen: 400 dagen |
| Beveiliging | Zie §1 |

### 2.5 Rechten en datalekken

- **Rechten van betrokkenen** (inzage, verwijdering): er staan geen namen in GramIQ; een verzoek gaat via de DPO, die de technische logs kan laten doorzoeken op IP-adres.
- **Datalek:** vermoeden → P1-incident ([SUPPORT_ONDERHOUD.md](SUPPORT_ONDERHOUD.md)) → DPO binnen 24 uur → melding bij de Gegevensbeschermingsautoriteit binnen 72 uur als er een risico is voor betrokkenen (art. 33).
