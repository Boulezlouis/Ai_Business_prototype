# Practicum 1: spreektekst bij de causale grafieken (± 2 minuten)

Tip: toon eerst de AS-IS, dan de TO-BE. Beide grafieken hebben exact dezelfde swimlanes, tijdas en posities; alleen de genummerde punten ① tot ⑥ veranderen. Zo zie je meteen waar GramIQ inspeelt.

## Slide 1: zonder GramIQ (AS-IS)

Dit is één winkeldag in de groente-afdeling, met een swimlane per actor: klant, kassa, groentebak, GramIQ (die hier nog niet bestaat, daarom gearceerd), en de medewerker die bijvult en bestelt.

① Een klant neemt groenten, de bak loopt leeg, maar niemand ziet het. ② Niemand weet wanneer de bak leeg zal zijn. ③ Of er bijgevuld wordt, hangt af van toeval: ziet de vakkenvuller de lege bak op zijn vaste ronde? ④ Intussen komt een klant bij een lege bak: een gemiste verkoop. ⑤ De medewerker bestelt op gevoel, ongeveer zoals vorige week. ⑥ De kassadata wordt nooit gebruikt, dus er is geen terugkoppeling: te veel besteld betekent bederf, te weinig betekent lege bakken.

## Slide 2: met GramIQ (TO-BE)

Op dezelfde plekken verandert nu het volgende.

① De weegschaal ziet elke gram die uit de bak gaat. ② AI 1 voorspelt wanneer de bak leeg is. ③ De vakkenvuller vult bij op een melding, niet op toeval. ④ De klant vindt verse groenten. ⑤ AI 2 berekent 's nachts het bestelvoorstel uit de kassadata. ⑥ Een dagrapport sluit de lus: vandaag leert morgen.

In detail zijn dat twee lussen:

1. **De bijvul-lus, de hele dag door (9u tot 22u).** Een klant neemt groenten uit de bak. De weegschaal ziet het gewicht dalen en stuurt dat via MQTT naar GramIQ. GramIQ filtert de ruis eruit (een hand in de bak, iemand die leunt) en berekent het verbruik van het laatste halfuur. Daarmee voorspelt AI 1 wanneer de bak leeg is, met een marge. Dreigt de bak leeg te raken, dan kleurt hij oranje of rood op het dashboard. De vakkenvuller beslist zelf of hij nu bijvult. Doet hij dat, dan springt het gewicht omhoog en rekent GramIQ meteen een nieuwe voorspelling uit: dat is de rode feedbacklus. Het gevolg voor de klant: hij vindt verse groenten in plaats van een lege bak, en de winkel mist geen verkoop. In de spits loopt die lus veel sneller en moet de medewerker kiezen welke bak eerst.

2. **De dag-lus, van vandaag naar morgen.** Om 4u 's nachts maakt AI 2 een bestelvoorstel per product, op basis van de kassadata tot en met gisteren en de inkoopprijs. De medewerker past het eventueel aan en bevestigt het. Overdag vergelijkt GramIQ wat er al verkocht is met wat er besteld werd. Na sluiting maakt GramIQ een dagrapport over hoe goed de AI zat, en de kassadata van vandaag wordt de input voor het bestelvoorstel van morgen. Zo leert vandaag morgen.

**Beslissingen.** De ruiten zijn beslissingen, en die neemt altijd een mens: GramIQ stelt voor, maar bestelt of vult nooit zelf.

**Verborgen factoren (Z).** Linksboven staan factoren die de drukte beïnvloeden maar die we niet rechtstreeks meten: weer, feestdagen, promoties, vakanties. Net als de latente variabelen Z in een causale graaf verklaren ze een deel van de fout van de AI. Die meten is een logische volgende stap.

## Mogelijke vragen

- **Waarom 80% marge?** Afweging tussen een lege bak en weggooien; bij een bak onder 25% zit AI 1 gemiddeld 50 min naast, tegenover 81 min voor een simpele berekening.
- **Is de weegschaal echt?** Nog gesimuleerd; de verkopen zijn echte kassadata (878.503 verkopen). De volgende stap is een pilot met echte weegschalen.
- **Waarom geen levering in de grafiek?** Die valt buiten de scope van GramIQ: wij leveren het bestelvoorstel, de groothandel doet de rest.
