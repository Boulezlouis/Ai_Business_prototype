# Support en onderhoud: wie doet wat?

## Rollen

| Rol | Wie (invullen) | Taak in één zin |
|---|---|---|
| **Productowner** | Lidl-management, sponsor van het project | Beslist over budget, prioriteiten en go/no-go |
| **Filiaalmanager** | Filiaalmanager pilotfiliaal | Eigenaar in het filiaal; eerste aanspreekpunt van de medewerkers |
| **Medewerkers groente** | Afdeling groente en fruit | Gebruiken het dashboard; melden problemen |
| **Lidl IT** | Helpdesk + infrastructuur | 1e lijn support; winkel-pc, netwerk, back-ups, monitoring van de beschikbaarheid |
| **GramIQ-team** | Ontwikkelaars / AI-team | 2e lijn: software, AI-model, AI-Ops, beveiligingsupdates |
| **Lidl BI** | Business intelligence | Levert de kassa-export (zonder klantgegevens) |
| **DPO** | Functionaris gegevensbescherming Lidl | Privacy en AVG, datalekken, DPIA |
| **Hardwareleverancier** | Leverancier weegschalen | Levert, kalibreert en vervangt weegschalen; firmware |

## RACI

**R** = voert uit · **A** = eindverantwoordelijk (precies één per taak) · **C** = wordt geraadpleegd · **I** = wordt geïnformeerd

| Taak | Product-owner | Filiaal-manager | Mede-werkers | Lidl IT | GramIQ-team | Lidl BI | DPO | Hardware-leverancier |
|---|---|---|---|---|---|---|---|---|
| **Livegang en beslissingen** | | | | | | | | |
| Go/no-go pilot en uitrol | **A** | C | I | C | R | | C | |
| Acceptatietest (UAT) | I | **A** | R | | R | | | |
| DPIA-screening en AI Act-grens bewaken | C | I | | | R | | **A** | |
| **Dagelijks gebruik** | | | | | | | | |
| Bijvullen en bestelling bevestigen | | **A** | R | | | | | |
| Probleem melden (1e lijn) | | **A** | R | R | I | | | |
| **Infrastructuur** | | | | | | | | |
| Installatie winkel-pc, netwerk (IoT-VLAN) | I | C | | **A**/R | C | | | |
| Beschikbaarheid bewaken (`/api/health`) | | | | **A**/R | I | | | |
| Nachtelijke back-up controleren, herstel testen (per kwartaal) | | | | **A**/R | C | | | |
| Beveiligingsupdates OS en Docker | | | | **A**/R | I | | | |
| **Weegschalen** | | | | | | | | |
| Weegschaal installeren, kalibreren | | C | | C | I | | | **A**/R |
| Defecte weegschaal vervangen (vervangtoestel op voorraad) | | C | | R | I | | | **A**/R |
| Weegschaal koppelen aan product of bak | | C | | R | **A** | | | |
| MQTT-wachtwoorden en certificaten (vernieuwen om de 2 jaar) | | | | R | **A** | | | C |
| **Software en AI** | | | | | | | | |
| Software-updates en bugfixes (2e lijn) | I | I | | C | **A**/R | | | |
| Kwetsbaarheden opvolgen (CI, wekelijkse scan) | | | | I | **A**/R | | | |
| AI-Ops weekrapport nakijken | I | I | | | **A**/R | | | |
| Kassa-export aanleveren | | | | C | I | **A**/R | C | |
| Model hertrainen (per kwartaal of bij alarm) | C | I | | | **A**/R | C | | |
| Nieuwe modelversie in gebruik nemen (na regressietest) | **A** | I | I | C | R | | | |
| Opleiding medewerkers (AI-geletterdheid) | I | **A** | I | | R | | | |
| **Incidenten** | | | | | | | | |
| Beveiligingsincident afhandelen | I | I | | R | R | | **A** | |
| Melding datalek aan de GBA (≤ 72 u) | I | I | | C | C | | **A**/R | |

## Supportmodel

```
Medewerker ──► Filiaalmanager ──► Lidl IT helpdesk (1e lijn) ──► GramIQ-team (2e lijn)
                                          │                            │
                                          └──► Hardwareleverancier     └──► DPO (privacy/beveiliging)
```

- **1e lijn (Lidl IT):** werkt de winkel-pc? (`/api/health`), netwerk, herstart, back-up terugzetten, weegschaal vervangen.
- **2e lijn (GramIQ-team):** fouten in de software, AI-alarmen, hertrainen, beveiligingsupdates.
- Prioriteiten en reactietijden: zie [SLA.md](SLA.md).

## Incidentprocedure

1. **Melden** bij de helpdesk met: filiaal, wat je ziet, sinds wanneer, welke bak.
2. **Prioriteit** bepalen (P1/P2/P3, [SLA.md](SLA.md)). Vermoeden van misbruik (vreemde gewichten, veel geweigerde berichten in `/api/aiops`, mislukte logins in het logbestand): altijd P1, DPO verwittigen.
3. **Workaround:** de afdeling werkt zoals vroeger (op zicht, eigen bestelling).
4. **Diagnose** (1e lijn):
   - `curl -k https://<host>/api/health` → `database` of `mqtt` false?
   - `docker compose -f deploy/docker-compose.prod.yml ps` en `... logs --tail 200 backend`
   - logbestand `gramiq.log` in het volume `gramiq-data`
5. **Oplossen** of doorsturen naar de 2e lijn met de logregels.
6. **Afsluiten** en, bij P1, binnen een week een korte evaluatie: oorzaak, wat we veranderen.

### Herstel na een defecte winkel-pc of database (RTO volgende werkdag)

```bash
# op de (vervang)pc, met de repository en deploy/.env, certs/ en mosquitto/wachtwoorden uit de kluis
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.prod.yml stop backend
docker compose -f deploy/docker-compose.prod.yml run --rm -v /pad/naar/backups:/backups backend \
    python /app/ops/onderhoud.py herstel /backups/gramiq-JJJJMMDD-HHMMSS.db
docker compose -f deploy/docker-compose.prod.yml start backend
```

Zonder Docker: `python ops/onderhoud.py herstel <bestand>` met de backend gestopt.

## Onderhoudskalender

| Wanneer | Wat | Wie | Hoe |
|---|---|---|---|
| Elke nacht 23:00 | Back-up (14 bewaard) + bewaartermijn toepassen | automatisch | `backup`-dienst in Compose / Taakplanner: `ops/onderhoud.py backup` |
| Elke minuut | Beschikbaarheid + AI-Ops-alarmen | automatisch | `/api/health`; `aiops_lus` in de backend, webhook naar Teams |
| Elke maandag | AI-Ops weekrapport nakijken; CI-scan op nieuwe kwetsbaarheden | GramIQ-team | `ops/onderhoud.py rapport` (exitcode 1 = actie nodig) |
| Elke maand | Updates OS, Docker-images, Python-pakketten (na groene CI) | Lidl IT + GramIQ-team | `deploy/requirements-prod.txt` bijwerken |
| Elk kwartaal | Hertrainen op nieuwe kassadata + regressietest; **herstel van een back-up testen** | GramIQ-team, Lidl IT | [TECHNISCH.md](TECHNISCH.md) § Hertrainen |
| Elk jaar | Herbeoordeling AI Act en privacy; rechten en wachtwoorden nakijken | DPO, productowner | [AI_ACT.md](AI_ACT.md) |
| Om de 2 jaar | Certificaat van de broker vernieuwen (vervaldatum noteren bij installatie!) | GramIQ-team | `deploy/maak_certificaten.sh` |

## Wijzigingsbeheer

- Elke wijziging via een pull request, groene CI verplicht, review door een tweede ontwikkelaar.
- Een wijziging die **mensen** raakt (personeelsgegevens, klanten, automatisch bestellen) start eerst een herbeoordeling AI Act + DPIA (DPO = A).
- Nieuwe modelversie: enkel na de regressietests en goedkeuring door de productowner; de vorige versie blijft bewaard om terug te kunnen.
