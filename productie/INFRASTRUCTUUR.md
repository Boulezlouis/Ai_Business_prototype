# Infrastructuur: waar draait het, hoe schaalt het, wat kost het?

## Keuze: winkel-pc (edge) voor de pilot, centraal enkel voor hertrainen

| | **A. Winkel-pc in het filiaal** (aanbevolen voor pilot) | B. Centraal in de cloud (EU) | C. Hybride (aanbevolen voor uitrol) |
|---|---|---|---|
| Waar | Mini-pc in het kantoor of de serverkast van het filiaal | Eén VM of container-platform voor alle filialen | A in elk filiaal + centrale plek voor hertrainen en AI-Ops-overzicht |
| Werkt zonder internet | ✅ ja: weegschalen, backend en tablets zitten op het winkelnetwerk | ❌ nee: internet weg = geen dashboard | ✅ ja |
| Bedrijfsdata verlaat de winkel | Nee | Ja (verwerkersovereenkomst nodig) | Enkel geaggregeerde dagcijfers, voor hertrainen |
| Beheer | Per filiaal (Lidl IT, op afstand) | Eén plek | Uitrol via images (Docker), centraal beheerd |
| Past bij het voorstel | "Model draait lokaal op de winkel-pc" (slide 9) | | Fase na de pilot |

**Waarom A voor de pilot:** het is één filiaal, de belasting is klein (4 tot 40 weegschalen, enkele
tablets), de winkel blijft werken als het internet uitvalt, en er gaan geen bedrijfsgegevens naar een
externe dienst. GramIQ is geen kritiek systeem: valt het uit, dan werkt de afdeling zoals vroeger.

## Opstelling in het filiaal

```mermaid
flowchart LR
    subgraph Winkelnetwerk["Winkelnetwerk (apart VLAN voor IoT)"]
        W1["Weegschaal 01..N<br/>ESP32 + load cell"] -- "MQTT over TLS :8883<br/>login per weegschaal" --> M
        subgraph PC["Winkel-pc (Docker Compose)"]
            M["Mosquitto<br/>TLS + ACL"] --> B["GramIQ-backend<br/>FastAPI · AI · SQLite"]
            C["Caddy<br/>HTTPS :443"] --> B
            K["Back-up<br/>elke nacht 23:00"] -.-> B
        end
        T["Tablet groenteafdeling<br/>+ pc filiaalmanager"] -- "HTTPS + login" --> C
    end
    B -. "nachtelijke kopie" .-> N[("NAS / tweede schijf")]
    KS["Kassa-export (CSV)"] -. "elke nacht" .-> B
```

- **Netwerk:** de weegschalen in een apart IoT-VLAN dat enkel poort 8883 van de winkel-pc mag bereiken.
  De winkel-pc staat niet open naar het internet (geen port forwarding). Beheer op afstand via de
  bestaande VPN van Lidl IT.
- **Software:** alles open source: Python, FastAPI, Mosquitto, Caddy, SQLite. Geen licentiekosten.
- **Installatie:** `deploy/docker-compose.prod.yml` (zie [TECHNISCH.md](TECHNISCH.md)). Zonder Docker kan
  het ook als Windows-dienst (NSSM) met dezelfde omgevingsvariabelen.

### Minimale specificaties winkel-pc

| | Minimum | Waarom |
|---|---|---|
| CPU | 4 kernen (bv. Intel N100) | De backend gebruikt < 5% van één kern bij 40 weegschalen |
| RAM | 8 GB | Backend ~1 GB (kassadata en modellen in het geheugen) |
| Schijf | 256 GB SSD | Database ~10 GB na 400 dagen met 40 weegschalen, plus 14 back-ups |
| Stroom | Kleine UPS | Netjes afsluiten bij stroompanne, geen beschadigde database |

## Hoe schaalt het?

Gemeten in de performantietests ([TESTPLAN.md](TESTPLAN.md)):

| Grootheid | Gemeten | Wat het betekent |
|---|---|---|
| Verwerkingssnelheid | 1.580 tot 2.150 berichten/s op één kern | Eén filiaal met 40 weegschalen stuurt 4 berichten/s: **400× reserve** |
| API-responstijd | p95 < 50 ms, en < 100 ms onder belasting (10 dashboards) | Ruim genoeg voor alle tablets van een filiaal |
| Database | ~228 MB per weegschaal per jaar | 40 weegschalen × 400 dagen ≈ 10 GB; de bewaartermijn houdt het begrensd |

**Schalen naar meer weegschalen in één filiaal:** niets te doen tot honderden weegschalen.
**Schalen naar meer filialen:** horizontaal: elk filiaal zijn eigen winkel-pc met dezelfde image.
Er is geen gedeelde database die een flessenhals wordt. Centraal komt enkel bij:
- **hertrainen** (per kwartaal) op de dagtotalen van alle filialen;
- een **AI-Ops-overzicht** over filialen heen (elke backend levert `/api/aiops`).

Pas bij die centrale functies is een server nodig, met PostgreSQL in plaats van SQLite.
Dit is een *won't* voor fase 2 ("meerdere winkels", slide 7).

## Wat kost het?

Indicatieve ramingen, exclusief btw. Hardwareprijzen vragen we op via offerte vóór de bestelling in week 1.

### Pilot (1 filiaal, 8 weken)

| Post | Eenmalig | Per jaar | Opmerking |
|---|---|---|---|
| Ontwikkeling fase 2 (27 dagen × €650) | €17.550 | | Uit het verbetervoorstel (slide 12) |
| Winkel-pc (mini-pc, 16 GB, 512 GB SSD) | €350 – €500 | | €0 als een bestaande pc gebruikt kan worden |
| UPS + externe schijf of NAS-ruimte voor back-ups | €150 – €250 | | |
| Weegschalen | [offerte leverancier] | | Zelfbouw (load cell + ESP32) ~€50 – €100 per stuk aan onderdelen; industriële wifi-weegschaal ~€150 – €400 per stuk |
| Pentest (beperkte scope) | €2.000 – €4.000 | | Externe partij, week 4 |
| Softwarelicenties | €0 | €0 | Alles open source |
| Stroom winkel-pc (~10 W) | | ~€25 | 88 kWh per jaar |
| **Totaal pilot zonder weegschalen** | **~€20.000 – €22.300** | | |

### Na de pilot: beheer per jaar (zie [SUPPORT_ONDERHOUD.md](SUPPORT_ONDERHOUD.md))

| Taak | Inspanning per jaar | Kost (€650/dag) |
|---|---|---|
| AI-Ops: weekrapport nakijken (30 min/week) | ~3,5 dagen | ~€2.300 |
| Hertrainen per kwartaal (incl. regressietest en go/no-go) | 4 dagen | €2.600 |
| Updates, kwetsbaarheden, certificaten (2 u/maand) | 3 dagen | €1.950 |
| Support 2e lijn (incidenten) | ~3 dagen | ~€1.950 |
| **Totaal centraal beheer** | **~13,5 dagen** | **~€8.800** |

Hertrainen en AI-Ops gebeuren centraal: die kost stijgt nauwelijks met het aantal filialen.
Per extra filiaal komt enkel de hardware (winkel-pc + weegschalen) en de installatie (~1 dag) erbij.

### Alternatief B ter vergelijking: cloud

Een kleine VM in een EU-regio (2 vCPU, 4 GB) kost ~€5 tot €40 per maand afhankelijk van de
leverancier, plus back-upopslag. De pc-kost valt weg. Daartegenover staan een internetverbinding
die altijd moet werken, een verwerkersovereenkomst, en weegschalen die over het internet
moeten communiceren (meer aanvalsoppervlak). Voor één filiaal weegt dat niet op tegen ~€500 hardware.
