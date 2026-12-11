# GramIQ: van POC naar MVP

Dit dossier beschrijft wat GramIQ nodig heeft om van prototype (POC) naar een product
te gaan dat in één echt filiaal kan draaien (MVP, de pilot uit het verbetervoorstel fase 2).
Het vertrekt van de checklist *"Wat nog ontbreekt vóór de livegang"* (slide 10) en zegt
per onderdeel wat er **gebouwd en getest** is, en wat er **nog moet gebeuren**.

| Onderdeel | Document |
|---|---|
| Testen: security, performantie, regressie, acceptatietest | [TESTPLAN.md](TESTPLAN.md) · [ACCEPTATIETEST.md](ACCEPTATIETEST.md) |
| Infrastructuur: waar draait het, hoe schaalt het, wat kost het? | [INFRASTRUCTUUR.md](INFRASTRUCTUUR.md) |
| Performantie en beschikbaarheid: welke SLA? | [SLA.md](SLA.md) |
| Beveiliging, privacy en AVG | [BEVEILIGING_PRIVACY_AVG.md](BEVEILIGING_PRIVACY_AVG.md) |
| AI Act: risiconiveau en verplichtingen | [AI_ACT.md](AI_ACT.md) |
| Documentatie: technisch | [TECHNISCH.md](TECHNISCH.md) |
| Documentatie: voor de gebruiker | [GEBRUIKERSHANDLEIDING.md](GEBRUIKERSHANDLEIDING.md) |
| Support en onderhoud (RACI) | [SUPPORT_ONDERHOUD.md](SUPPORT_ONDERHOUD.md) |
| AI-Ops: kwaliteit van de AI na de livegang | [AIOPS.md](AIOPS.md) |

## Stand van zaken (4 december 2026)

| Onderdeel | Prototype (POC) | Nu (MVP-klaar in code) | Nog nodig vóór de livegang |
|---|---|---|---|
| **Beveiliging** | Weegschalen zonder login, geen invoercontrole, CORS `*`, `/docs` publiek, databasepad (Windows-gebruikersnaam) in de API | MQTT met login, TLS en rechten per weegschaal; strikte invoercontrole; login op dashboard en API; rate limit; beveiligingsheaders; `/docs` uit; geen paden meer in antwoorden; productiemodus weigert te starten als iets onveilig is | Pentest door een derde partij in de pilotopstelling; firmware van de weegschalen beveiligen (zie BEVEILIGING) |
| **Weegschalen** | Gesimuleerd | Firmware-contract vastgelegd (topic, JSON, login per weegschaal, TLS) | Echte hardware kiezen, kalibreren, testen met 2–3 weegschalen |
| **Data en model** | Getraind op één Chinese supermarkt | Regressietests bewaken het model; AI-Ops meet de echte fout | Hertrainen op eigen kassadata; feestdagen en promoties toevoegen (fase 2, week 2–3) |
| **Infrastructuur** | `python start.py` op een laptop | Docker Compose voor de winkel-pc (Mosquitto + backend + Caddy HTTPS + nachtelijke back-up); onderhoudsscript | Winkel-pc of VM bestellen; installatie door Lidl IT; back-up naar een tweede schijf of NAS |
| **Testen** | 27/27 E2E-tests (website) | 170 geautomatiseerde tests + 9 performantietests, belastingstest, kwetsbaarheidsscans, CI bij elke commit | Acceptatietest door de medewerkers in week 8 van de pilot |
| **AI-Ops** | Geen | Elke voorspelling wordt achteraf getoetst; alarmen bij te grote fout, weigeringen of een stille weegschaal; weekrapport | Drempels bijstellen na 4 weken pilotdata; webhook naar het Teams-kanaal van de beheerder |
| **Menselijk toezicht en beheer** | Bestelvoorstel enkel om te lezen; weegschaal koppelen enkel in de database | Medewerker bevestigt of past elke bestelling aan (reden uit een vaste lijst bij afwijking), AI-Ops volgt hoe vaak; tabblad *Beheer* om weegschalen te koppelen en producten toe te voegen, met aparte beheerderscode en logboek | Echte kassa-export als bron voor de kassacodes; bestelling doorsturen naar het bestelsysteem van Lidl (buiten scope MVP) |
| **Support en opleiding** | Geen | RACI, incidentprocedure, onderhoudskalender, gebruikershandleiding | 30 min opleiding per medewerker; namen invullen in de RACI |

## Wat er in de code veranderde

Alle wijzigingen staan in `real_data_prototype/GramIQ_RealData/`:

| Bestand | Wat |
|---|---|
| `backend/validatie.py` | **nieuw**: invoercontrole op elk MQTT-bericht (lost de crash uit testrapport fase 1 op) |
| `backend/beveiliging.py` | **nieuw**: login, rate limit, beveiligingsheaders, `/docs` uit |
| `backend/config.py` | **nieuw**: alle instellingen via omgevingsvariabelen; demo- of productiemodus (*fail closed*) |
| `backend/main.py` + `frontend/src/Beheer.jsx` | bestelling bevestigen of aanpassen (menselijk toezicht), weegschaal koppelen en producten toevoegen (beheer), logboek |
| `backend/aiops.py` | **nieuw**: monitoring van de AI-kwaliteit na de livegang |
| `backend/main.py` | gebruikt het bovenstaande; nieuwe routes `/api/health` en `/api/aiops`; MQTT met login en TLS |
| `backend/database.py` | tabellen voor AI-Ops en audit; back-up, bewaartermijn, integriteitscontrole; geen pad meer in de API; dubbele index weg (20% minder schijfruimte) |
| `mqtt_broker.py` | login, rechten per gebruiker, limiet op pakketgrootte en aantal verbindingen, optioneel TLS |
| `simulator/simulator.py`, `start.py` | ook de demo draait met login: bij elke start nieuwe willekeurige wachtwoorden |
| `frontend/src/App.jsx` | paneel *Kwaliteit van de AI*; Vite 8 (lost 2 kwetsbaarheden op) |
| `ops/onderhoud.py` | **nieuw**: back-up, herstel, opruimen, controle, AI-Ops weekrapport |
| `deploy/` | **nieuw**: Dockerfile, Docker Compose voor productie, Mosquitto met TLS en ACL, Caddy (HTTPS), scripts voor certificaten en MQTT-gebruikers |
| `tests/` | **nieuw**: securitytests, regressie, performantie, AI-Ops, onderhoud, belastingstest |
| `docs/index.html` (3D-demo) | Google Fonts verwijderd (lekte IP-adressen van bezoekers) |
| `.github/workflows/tests.yml` | **nieuw**: tests en kwetsbaarheidsscans bij elke push |

## Go/no-go-criteria voor de livegang in het pilotfiliaal

De livegang gaat pas door als **alle** punten afgevinkt zijn:

- [ ] Alle geautomatiseerde tests groen in CI (functioneel, security, regressie, performantie)
- [ ] Geen kwetsbaarheden met ernst *hoog* of *kritiek* (pip-audit, npm audit, bandit)
- [ ] Backend start in `GRAMIQ_MODUS=productie` (en weigert dus geen enkele beveiligingsinstelling)
- [ ] Pentest uitgevoerd, alle bevindingen *hoog* opgelost
- [ ] Belastingstest op de winkel-pc geslaagd met het echte aantal weegschalen (`tests/belastingstest.py`)
- [ ] Back-up én herstel één keer echt uitgevoerd en getimed
- [ ] Model hertraind op eigen kassadata en niet slechter dan de simpele regel (regressietest)
- [ ] DPIA-screening afgerond en ondertekend door de DPO
- [ ] Medewerkers groente opgeleid (30 min), handleiding ligt in het filiaal
- [ ] RACI ingevuld met namen en goedgekeurd door filiaalmanager en Lidl IT
- [ ] Acceptatietest: alle *must*-scenario's geslaagd ([ACCEPTATIETEST.md](ACCEPTATIETEST.md))
