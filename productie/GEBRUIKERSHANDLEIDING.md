# GramIQ: handleiding voor de groenteafdeling

*Hoort bij de opleiding van 30 minuten. Hang de korte versie (pagina 1) bij de tablet.*

---

## Pagina 1: in het kort

**GramIQ weegt elke groentebak.** Op de tablet zie je hoeveel er nog ligt, wanneer de bak
waarschijnlijk leeg is, en hoeveel er besteld moet worden.

**Jij beslist altijd.** GramIQ geeft voorstellen. Het bestelt niets zelf en beoordeelt niemand.

| Kleur op de bak | Betekent | Wat doe je? |
|---|---|---|
| 🟢 **In orde** | Genoeg voorraad | Niets |
| 🟠 **Binnenkort bijvullen** | Minder dan 25%, of leeg binnen 45 min | Plan het bijvullen in |
| 🔴 **Nu bijvullen!** | Minder dan 10%, of leeg binnen 15 min | Vul nu bij |
| 🟤 **LEEG** | Bak is leeg | Vul meteen bij |

**Iets werkt niet?** Zie pagina 3, of bel de contactpersoon die hieronder staat.

```
Contact bij problemen (invullen bij installatie):
  Filiaalmanager:             __________________   tel. __________
  Lidl IT helpdesk (1e lijn): __________________   tel. __________
```

---

## Pagina 2: het dashboard

**Openen:** op de tablet, favoriet *GramIQ* (of `https://gramiq.winkel.lan`). Meld je aan op de
aanmeldpagina met de filiaallogin (die staat in de wachtwoordkluis van de filiaalmanager, niet op een briefje
bij de tablet). Na 12 uur of met de knop **Afmelden** meld je opnieuw aan.

### Tabblad 📡 Live winkel

**1. De bakken.** Per bak zie je:
- **Gewicht** en hoe vol de bak is (%), en ongeveer hoeveel stuks er nog liggen.
- **AI-voorspelling: leeg om 13:32** met een **marge** (bv. 12:29 – 16:26). Het echte moment valt
  meestal binnen die marge, niet altijd. Hoe dichter bij leeg, hoe nauwkeuriger.
- Klik op een bak voor de grafiek van de laatste 4 uur.

**2. Bestelvoorstel.** Per product hoeveel kg er besteld moet worden. Het voorstel:
- is berekend om 4 uur 's nachts met de verkoop tot en met gisteren;
- is groot genoeg voor **ongeveer 8 op de 10 dagen**, plus het normale bederf;
- is **een voorstel**: jij past het aan als je iets weet wat GramIQ niet weet (zie hieronder).

**Bestelling bevestigen.** In de kolom *Jouw bestelling* staat het voorstel al ingevuld.
- Klopt het? Klik **Bevestig**.
- Wil je meer of minder? Typ de hoeveelheid. Wijk je meer dan 10% af, kies dan **waarom**
  (feestdag of actie, weer, nog voorraad in het magazijn, levering, kwaliteit, andere reden).
  Zo leert GramIQ wat het mist. Er wordt niet bijgehouden *wie* bevestigde.
- Je kan het dezelfde dag nog wijzigen met **Wijzig**.

**3. Kwaliteit van de AI.** Hier zie je of GramIQ de laatste week goed voorspelde:
hoeveel minuten het ernaast zat, of de bestelling volstond, en of er een weegschaal stil viel.
Staat er een **rode melding**, verwittig dan de filiaalmanager.

### Tabblad 🧪 AI-lab

Om uit te proberen hoe GramIQ rekent ("wat als de bak om 10 uur nog maar voor 25% vol is?").
Het verandert niets in de winkel.

---

## Pagina 3: goed om te weten

### Wat GramIQ wel en niet kan (AI-geletterdheid)

| GramIQ kan | GramIQ kan **niet** |
|---|---|
| Zien hoeveel er nog in een bak ligt (op enkele grammen) | Zien of de groenten nog vers zijn |
| Voorspellen wanneer een bak leeg raakt, op basis van hoe druk het vandaag is | Weten dat er morgen een feestdag, een actie of mooi weer is |
| Een bestelvoorstel maken uit de verkoop van de vorige weken | Weten dat de levering te laat is of dat een product uitverkocht is bij de groothandel |

**Drukke dagen:** GramIQ onderschat dagen die veel drukker zijn dan normaal (feestdagen, acties).
Op zo'n dag mag en moet je zelf extra bestellen. Het paneel *Kwaliteit van de AI* waarschuwt ook als
het merkt dat het veel drukker is dan normaal.

**Iemand leunt op de bak of zet er een krat op?** Geen probleem: GramIQ filtert korte pieken weg.

### Wat GramIQ niet doet

- GramIQ **bestelt nooit zelf**.
- GramIQ houdt **niet bij wie** bijvult of hoe snel. Er is geen rapport per medewerker of per shift,
  en de gegevens mogen daar ook niet voor gebruikt worden.
- GramIQ gebruikt **geen camera's** en stuurt geen gegevens naar externe AI-diensten.

### Problemen oplossen

| Wat zie je? | Wat doe je? |
|---|---|
| *Gebruikersnaam of wachtwoord klopt niet* | Wachtwoord nakijken (hoofdletters). Na 10 foute pogingen even wachten (1 minuut). |
| Plots terug op de aanmeldpagina | De sessie is verlopen (na 12 uur) of de computer is herstart: opnieuw aanmelden. |
| *Backend niet bereikbaar* bovenaan | Wacht 2 minuten (herstart vanzelf). Blijft het: bel Lidl IT. Werk intussen zoals vroeger. |
| Eén bak verandert niet meer, of *stil gevallen* in het paneel | Kijk of de weegschaal stroom heeft en of er niets onder klem zit. Blijft het: meld het aan de filiaalmanager. |
| Gewicht klopt duidelijk niet (bv. lege bak toont 3 kg) | Iets ligt op de weegschaal of de bak staat scheef. Blijft het: melden (opnieuw kalibreren). |
| Bestelvoorstel ontbreekt | Werk zoals vroeger en meld het. |
| Een nieuwe bak of een ander product in een bak | Vraag de filiaalmanager om dit te laten aanpassen. De beheerder doet dat in het tabblad ⚙️ *Beheer* (met de beheerderscode). |

### Waar komen de gegevens vandaan?

Alles draait op een computer in het filiaal. De gegevens blijven in de winkel en worden na
400 dagen automatisch verwijderd.
