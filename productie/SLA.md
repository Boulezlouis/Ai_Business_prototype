# Performantie en beschikbaarheid: welke SLA verwacht de klant?

## Hoe kritiek is GramIQ?

GramIQ is een **hulpmiddel**, geen kritiek systeem. Valt het uit, dan:
- verkoopt de winkel gewoon verder (de kassa hangt er niet van af);
- vult de groenteafdeling bij zoals vroeger: op zicht;
- bestelt de afdeling zoals vroeger (de AI geeft enkel een **voorstel**, een medewerker beslist altijd).

Er is dus geen 24/7-dienst of 99,99% nodig. Wat wel telt: het **bestelvoorstel** moet er 's ochtends
zijn, en het dashboard moet werken **tijdens de openingsuren**, want dan heeft het nut. Een
SLA die hoger ligt dan nodig kost geld zonder dat de winkel er iets aan heeft.

## Voorstel SLA (pilot)

| | Doel | Hoe gemeten |
|---|---|---|
| **Servicevenster** | Openingsuren van het filiaal (bv. ma–za 8:00–20:00) + bestelvoorstel klaar om 6:00 | |
| **Beschikbaarheid dashboard** | ≥ 99,0% binnen het servicevenster (≈ hoogstens 45 min onderbreking per maand) | `/api/health` elke minuut (uptime-monitor van Lidl IT) |
| **Bestelvoorstel** | Op ≥ 98% van de dagen om 6:00 beschikbaar | AI-Ops: `bestel_evaluaties` |
| **Actualiteit** | Een meting staat binnen 30 s op het dashboard | Acceptatietest scenario 4 |
| **Responstijd API** | p95 < 200 ms | Performantietests (gemeten: p95 < 50 ms) |
| **Datakwaliteit** | ≥ 95% van de berichten aanvaard; weegschaal die > 2 min stil valt = alarm | AI-Ops: `datakwaliteit` |
| **Kwaliteit AI** | Leeg-model gemiddeld ≤ 75 min fout (1,5× de test); bestelling volstaat op ≥ 70% van de dagen | AI-Ops, rollend over 7 dagen ([AIOPS.md](AIOPS.md)) |
| **RPO** (hoeveel data mag verloren gaan) | 24 uur | Nachtelijke back-up; de weegschalen bufferen bij een onderbreking ook zelf (backlog-item *buffer bij wifi-uitval*) |
| **RTO** (hoe snel terug) | 4 werkuren voor software; volgende werkdag als de winkel-pc defect is | Herstelprocedure in [SUPPORT_ONDERHOUD.md](SUPPORT_ONDERHOUD.md), één keer getimed vóór de livegang |

## Reactietijden bij incidenten

| Prioriteit | Voorbeeld | Reactie | Oplossing of workaround |
|---|---|---|---|
| **P1** | Dashboard en bestelvoorstel volledig weg tijdens de openingsuren; vermoeden van een beveiligingsincident | 1 uur (werkdagen) | 4 werkuren |
| **P2** | Eén weegschaal defect; AI-Ops-alarm op de kwaliteit | Volgende werkdag | 3 werkdagen (vervangweegschaal op voorraad) |
| **P3** | Vraag, kleine fout in de weergave | 3 werkdagen | Volgende release |

Een beveiligingsincident is altijd P1, en een datalek moet binnen 72 uur gemeld worden aan de
Gegevensbeschermingsautoriteit (zie [BEVEILIGING_PRIVACY_AVG.md](BEVEILIGING_PRIVACY_AVG.md)).

## Hoe halen we dat?

| Risico | Maatregel |
|---|---|
| Backend crasht | Docker `restart: unless-stopped` + healthcheck; elke fout in een bericht wordt opgevangen (getest) |
| Winkel-pc valt uit | UPS; image en back-up liggen klaar om op een vervang-pc te zetten (RTO volgende werkdag) |
| Database beschadigd | WAL-modus; elke back-up wordt gecontroleerd (`integrity_check`); herstel met `ops/onderhoud.py herstel` |
| Wifi valt weg | Weegschalen verbinden automatisch opnieuw; backend aanvaardt metingen tot 1 dag oud (buffer) |
| Internet valt weg | Niets: alles draait lokaal |
| Certificaat verloopt | Vervaldatum in de onderhoudskalender (geldig 2 jaar) |
| AI wordt stilaan slechter | AI-Ops-alarm, hertrainen per kwartaal |

## Na de pilot

Bij een uitrol over meerdere filialen hoort een formele SLA tussen Lidl IT (1e lijn) en het
GramIQ-team (2e lijn), met dezelfde doelen per filiaal en een maandrapport uit `/api/aiops`.
