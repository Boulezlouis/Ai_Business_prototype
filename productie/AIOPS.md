# AI-Ops: de kwaliteit van de AI bewaken na de livegang

Het model werd één keer getest, op januari tot juni 2023. In de winkel kan het daarna stilaan slechter
worden zonder dat iemand het merkt: een ander assortiment, een seizoen dat het model nooit zag, een
feestdag, een weegschaal die verkeerd meet. AI-Ops meet daarom **continu, met de echte uitkomst**, hoe goed
de voorspellingen waren, en slaat alarm als het misloopt.

Code: `backend/aiops.py` · API: `GET /api/aiops` · dashboard: paneel *Kwaliteit van de AI* ·
weekrapport: `python ops/onderhoud.py rapport`.

## Wat wordt er gemeten?

| Signaal | Hoe | Referentie (testrapport) |
|---|---|---|
| **Fout "wanneer is de bak leeg?"** | Elke voorspelling bij een bak onder 25% wordt bewaard. Raakt de bak echt leeg (< 3%), dan wordt voor elke bewaarde voorspelling de fout berekend, in **open minuten** (de nacht telt niet), voor het model én voor de simpele regel *gewicht ÷ verbruik* | AI 50 min, simpele regel 81 min |
| **Dekking van de marge** | Viel het echte moment binnen de getoonde marge? | 84% |
| **"Zeker gemist"** | Het personeel vulde bij terwijl er nog voorraad lag, maar de bovengrens van de marge was al voorbij: de AI riep zeker te vroeg *leeg*. Nodig omdat bakken meestal bijgevuld worden vóór ze echt leeg zijn (uitkomst onbekend = *gecensureerd*) | zo laag mogelijk |
| **Bestelling volstond?** | Na elke dag: was de veilige hoeveelheid ≥ de echte verkoop? Plus de fout in kg | 78% van de dagen, 4,7 kg |
| **Datakwaliteit** | Aantal aanvaarde en geweigerde berichten per reden; weegschalen die > 2 min niets sturen | ≥ 95% aanvaard |
| **Menselijk toezicht** | Hoe vaak passen de medewerkers het bestelvoorstel aan (> 0,5 kg én > 10%), met welke reden? Enkel totalen, nooit per persoon | zo laag mogelijk; de redenen tonen wat het model mist (bv. feestdagen) |
| **Drift** | Hoe vaak het model buiten zijn comfortzone werkt: dag ≥ 2× drukker dan normaal (de bekende zwakte: feestdagen), voorspelling afgekapt op de horizon | |

## Drempels en alarmen

Rollend venster van 7 dagen. Pas een oordeel bij genoeg waarnemingen (≥ 30 voorspellingen en ≥ 5 keer
echt leeg; ≥ 7 dagen voor de bestelling), anders *onvoldoende data* en geen vals alarm.

| Status | Leeg-model | Bestelling | Datakwaliteit |
|---|---|---|---|
| 🟢 ok | binnen de normen | ≥ 70% volstond | |
| 🟠 waarschuwing | fout > 1,2× test (60 min) of dekking < 75% | < 70% | > 20% van de voorspellingen op een dag die 2× drukker is |
| 🔴 alarm | fout > 1,5× test (75 min), dekking < 65%, of **niet meer beter dan de simpele regel** | < 60% | > 5% geweigerd, of een weegschaal stil |

Menselijk toezicht (≥ 14 bevestigde bestellingen): 🟠 waarschuwing als meer dan de helft van de voorstellen aangepast wordt.

Bij elke overgang naar een hogere status: een logregel (WARNING) en, met `GRAMIQ_ALARM_WEBHOOK`, een
bericht in het Teams- of Slack-kanaal van de beheerder. De backend controleert dit elke minuut, ook als
niemand naar het dashboard kijkt.

## Wat doe je bij een alarm? (runbook)

| Alarm | Eerst kijken | Actie |
|---|---|---|
| Weegschaal stil | Stroom, wifi, `docker compose logs mosquitto` | 1e lijn: weegschaal herstarten of vervangen |
| Veel geweigerde berichten | Reden in `/api/aiops` → `geweigerd_per_reden`. `gewicht_buiten_bereik` bij één bak = defect of kalibratie; `topic_bak_verschilt` of mislukte logins = **mogelijk misbruik** | Defect: leverancier. Misbruik: P1-beveiligingsincident, DPO |
| Dag veel drukker dan normaal | Feestdag, actie, evenement in de buurt? | Medewerkers verwittigen: zelf extra bestellen. Datum noteren voor de feestdagenkalender van het model |
| Bestelling volstond te weinig | Eén drukke periode of structureel? `per_bak` in het rapport | Structureel: hertrainen naar voren halen; tijdelijk de zekerheid verhogen (90% i.p.v. 80%, fase 2 punt ⑥) |
| Medewerkers passen het voorstel vaak aan | Welke reden? `menselijk_toezicht.redenen` in `/api/aiops` | *feestdag of actie*: datums noteren voor de feestdagenkalender en hertrainen. *Voorraad magazijn*: voorraad meenemen in het model (backlog). Zonder duidelijke reden: vertrouwen bespreken in de opleiding |
| Leeg-model slechter dan de simpele regel | Gewijzigd assortiment, andere bakgrootte, kalibratie? | Productgegevens nakijken (stukgewicht, capaciteit); hertrainen; tot dan toont het dashboard de marge, de medewerker beslist |

## Hertrainen: wanneer en hoe

- **Gepland:** elk kwartaal, op de kassadata van het filiaal (en later van alle filialen).
- **Ongepland:** twee weken na elkaar een alarm op het leeg-model of de bestelling.
- **Go/no-go:** een nieuw model gaat enkel live als de regressietests slagen (`tests/test_regressie.py`):
  beter dan de simpele regel, dekking ≥ 75%, bestelling volstaat ≥ 70% op een testperiode die het nooit zag.
  De vorige modelversie blijft bewaard om terug te kunnen.

## Bewezen op historische data

Een replay door de echte backend (`tests/replay.py`) van twee weken uit de testperiode:

| Week | Bestelling volstond | Dagen ≥ 2× drukker | AI-Ops |
|---|---|---|---|
| 1–7 juni 2023 (gewoon) | 86% | < 13% | 🟢 geen alarm op de bestelling |
| 16–22 januari 2023 (Chinees Nieuwjaar) | 50% | 26% | 🔴 **alarm**: "bestelling volstond op 50% van de dagen" + "dag 2× drukker dan normaal: feestdag of actie?" |

Dat is precies de zwakte uit het verbetervoorstel (slide 4: 168 kg verwacht, 420 kg verkocht op 20 januari).
Zonder AI-Ops zou de winkel dat pas merken aan lege bakken. Met AI-Ops komt de melding de dag zelf.

**Wat de replay ook liet zien:** omdat het personeel meestal bijvult vóór een bak echt leeg is, zijn er
in een gewone week weinig echte leeg-momenten (2 in 7 dagen), te weinig om het leeg-model te beoordelen.
Daarom het signaal *zeker gemist* en de minimumdrempel van 5 leeg-momenten. Tijdens de pilot moeten de
drempels na 4 weken bijgesteld worden met echte data.
