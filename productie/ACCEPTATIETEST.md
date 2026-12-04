# Acceptatietest door de gebruiker (UAT)

**Wanneer:** week 8 van de pilot (na 3 weken gewoon gebruik, zodat de medewerkers het kennen).
**Wie test:** 3 medewerkers van de groenteafdeling (verschillende shifts) + de filiaalmanager.
**Wie begeleidt:** iemand van het GramIQ-team, die enkel observeert en noteert: niet helpen, niet uitleggen.
**Duur:** 45 minuten per medewerker, tijdens een rustig moment, in de winkel zelf, op de tablet van de afdeling.
**Doel:** beslissen of GramIQ goed genoeg is om na de pilot te behouden. De vraag is niet *"werkt de code?"*
(dat bewijzen de geautomatiseerde testen) maar *"kunnen en willen de medewerkers er echt mee werken?"*

## Voorbereiding

- [ ] Weegschalen draaien minstens 3 weken in het filiaal; AI-Ops-status niet op *alarm*
- [ ] Elke tester heeft de opleiding van 30 minuten gevolgd en heeft de handleiding gekregen
- [ ] Aftekenformulier (onderaan) afgedrukt per tester
- [ ] Afspraak met de filiaalmanager: tijdens de test telt het werk van de tester niet mee voor de afdeling

## Scenario's

Prioriteit: **M** = moet slagen voor een *go*; **S** = belangrijk, een fout leidt tot een verbeterpunt.

| # | Prio | Scenario (zo krijgt de tester het) | Acceptatiecriterium |
|---|---|---|---|
| 1 | M | "Open het dashboard op de tablet en log in." | Ingelogd binnen 1 minuut, zonder hulp |
| 2 | M | "Welke bak moet je als eerste bijvullen?" | Juiste bak gekozen binnen 30 seconden (kleur + status) |
| 3 | M | "Hoe laat is de broccoli volgens het systeem leeg?" | Leest het tijdstip én de marge correct af |
| 4 | M | "Vul bak X bij (echt, met de krat)." | Het dashboard toont het nieuwe gewicht binnen 30 seconden; de status springt naar *In orde* |
| 5 | M | "Hoeveel paprika moet er morgen besteld worden?" | Vindt het bestelvoorstel en leest de juiste hoeveelheid af |
| 6 | M | "Je vindt dat de bestelling te hoog is. Pas ze aan en bevestig." | Weet dat het een **voorstel** is en dat zij/hij beslist; past de hoeveelheid aan in *Jouw bestelling*, kiest een reden en bevestigt binnen 1 minuut |
| 7 | M | "Iemand leunt op de bak. Wat gebeurt er op het scherm?" | Geen vals alarm (ruisfilter); hoogstens een korte schommeling |
| 8 | S | "Een weegschaal geeft geen gegevens meer. Hoe merk je dat, en wie bel je?" | Ziet *stil gevallen* in het paneel *Kwaliteit van de AI* en noemt de juiste contactpersoon (handleiding/RACI) |
| 9 | S | "Klopte de bestelling van gisteren?" | Vindt in het paneel *Kwaliteit van de AI* of de bestelling volstond |
| 10 | S | "Het is een drukke dag (actie, feestdag). Mag je het systeem blind volgen?" | Weet dat de AI drukke dagen onderschat en dat zij/hij zelf extra mag bestellen |
| 12 | S | De beheerder: "Er komt een nieuwe weegschaal onder de witloof." | Voegt het product toe en koppelt de weegschaal in het tabblad *Beheer*, met de beheerderscode; de bak verschijnt op het dashboard |
| 11 | S | De filiaalmanager: "Kun je zien hoe snel een medewerker bijvult?" | **Nee**, en de manager weet waarom (AI Act, afspraak; zie AI_ACT.md) |

## Meetpunten naast de scenario's

| Wat | Hoe | Doel voor *go* |
|---|---|---|
| Gebruiksgemak | SUS-vragenlijst (10 vragen, score 0–100) na de test | ≥ 68 (bovengemiddeld) |
| Vertrouwen | "Hoeveel vertrouw je het bestelvoorstel?" (1–5) | gemiddeld ≥ 3,5 |
| Werkdruk | "Geeft GramIQ je meer of minder werk?" (1 = veel meer, 5 = veel minder) | gemiddeld ≥ 3 (niet meer werk) |
| Effect in de winkel | uit AI-Ops en kassadata, pilot vs. dezelfde weken vorig jaar | minder minuten lege bak, bestelling volstaat ≥ 75% van de dagen |

## Beslisregel

- **Go:** alle M-scenario's geslaagd bij alle testers, en de doelen voor gebruiksgemak en werkdruk gehaald.
- **Go met voorwaarden:** een M-scenario faalt bij één tester door een uitlegprobleem (handleiding of opleiding aanpassen) of een S-scenario faalt.
- **No-go:** een M-scenario faalt bij meerdere testers, of de werkdruk scoort < 3.

## Aftekenformulier

```
GramIQ acceptatietest, filiaal: ______________________   datum: ____ / ____ / ________

Tester (functie, geen naam nodig): __________________   shift: ☐ vroeg ☐ laat

Scenario  1 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario  2 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario  3 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario  4 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario  5 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario  6 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario  7 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario  8 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario  9 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario 10 ☐ geslaagd ☐ niet     opmerking: ____________________________________
Scenario 11 ☐ geslaagd ☐ niet     opmerking: ____________________________________

SUS-score: ______   Vertrouwen (1-5): ____   Werkdruk (1-5): ____

Wat moet er absoluut beter? ____________________________________________________

Besluit filiaalmanager:  ☐ go   ☐ go met voorwaarden   ☐ no-go

Handtekening filiaalmanager: ______________   Handtekening GramIQ-team: ______________
```

De resultaten (zonder namen) gaan naar het evaluatierapport voor de go/no-go in week 13.
