"""
AI-Ops: de kwaliteit van de AI-output bewaken NA de livegang.

Tijdens het trainen werd het model één keer getest (jan-jun 2023). In de winkel kan
de kwaliteit later zakken: ander assortiment, een feestdag, een defecte weegschaal,
een seizoen dat het model nooit zag. Deze module meet daarom live, met de échte
uitkomst, hoe goed de voorspellingen waren:

1. "Wanneer is de bak leeg?"  Elke voorspelling die gemaakt wordt terwijl de bak
   onder 25% zit, wordt bewaard. Raakt de bak daarna echt leeg (< 3%), dan wordt
   voor elke bewaarde voorspelling de fout berekend (model én simpele regel
   gewicht/verbruik) en of het echte moment binnen de marge viel. Wordt de bak
   eerder bijgevuld, dan is de uitkomst onbekend (gecensureerd) en telt de
   voorspelling niet mee. Zelfde maatstaf als het testrapport: MAE_model_bak_laag.
   De fout wordt geteld in open minuten (de nacht telt niet mee), net als het model.
   Omdat het personeel meestal bijvult vóór een bak echt leeg is, zijn er weinig echte
   leeg-momenten. Daarom ook een signaal dat wél vaak meetbaar is: "zeker gemist" =
   het personeel vulde bij terwijl er nog voorraad lag, maar de BOVENgrens van de
   marge was toen al voorbij (de AI riep te vroeg 'leeg'; dat is zeker fout).

2. "Hoeveel bestellen?"  Na elke dag: volstond de veilige hoeveelheid voor wat er
   echt verkocht werd? Zelfde maatstaf als het testrapport (78% van de dagen).

3. Datakwaliteit: geweigerde berichten per reden, weegschalen die stil vallen.

4. Drift: hoe vaak het model buiten zijn comfortzone werkt (veel drukker dan normaal,
   voorspelling afgekapt op de horizon). Drukke dagen zijn de bekende zwakte.

5. Menselijk toezicht: hoe vaak passen de medewerkers het bestelvoorstel aan, en waarom?
   Vaak aanpassen = het voorstel klopt niet (of wordt niet vertrouwd). De redenen
   (bv. 'feestdag of actie') tonen wat het model mist. Enkel totalen, nooit per persoon.

Drempels (rollend venster van 7 dagen, enkel met genoeg waarnemingen):
    waarschuwing  fout > 1,2 x testfout  of  dekking marge < 75%  of  volstond < 70%
    alarm         fout > 1,5 x testfout  of  dekking marge < 65%  of  volstond < 60%
                  of de AI is niet meer beter dan de simpele regel
Bij elke overgang naar alarm: logregel (WARNING) en optioneel een POST naar
GRAMIQ_ALARM_WEBHOOK (bv. Teams/Slack-kanaal van de beheerder).
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from collections import Counter
from datetime import datetime, timedelta

from features import open_minuten_tussen

log = logging.getLogger("gramiq.aiops")

LAAG_PCT = 25.0         # enkel voorspellingen bij een bak onder 25% (zoals het testrapport)
LEEG_PCT = 3.0          # status 'leeg'
WEER_VOL_PCT = 10.0     # pas na boven 10% kan een bak opnieuw 'leeg raken'
STIL_NA_S = 120         # weegschaal stil als er 2 minuten (echte tijd) niets binnenkwam
MIN_WAARNEMINGEN = 30   # minder voorspellingen geëvalueerd = nog geen oordeel
MIN_LEEG_MOMENTEN = 5   # en minstens zoveel keer echt leeg (anders telt één toevallige dag te zwaar)
MIN_DAGEN = 7
MIN_BEVESTIGD = 14      # bevestigde bestellingen nodig voor een oordeel over het menselijk toezicht
VENSTER_DAGEN = 7

NIVEAU = {"ok": 0, "onvoldoende_data": 0, "waarschuwing": 1, "alarm": 2}


class AiMonitor:
    def __init__(self, db, referentie_leeg: dict | None, referentie_bestel: dict | None,
                 webhook: str | None = None):
        self.db = db
        ref = referentie_leeg or {}
        self.ref_leeg = {"mae_model_min": ref.get("MAE_model_bak_laag"),
                         "mae_baseline_min": ref.get("MAE_baseline_bak_laag"),
                         "dekking_marge": ref.get("dekking_marge")}
        rb = referentie_bestel or {}
        self.ref_bestel = {"volstond": rb.get("genoeg_met_bestelling"), "mae_kg": rb.get("MAE_model_kg")}
        self.webhook = webhook
        self._lock = threading.Lock()
        self.open: dict[str, list[dict]] = {}       # bak -> nog niet geëvalueerde voorspellingen
        self.was_leeg: dict[str, bool] = {}
        self.bijvulling: dict[str, float | None] = {}
        self.ontvangen = 0
        self.geweigerd: Counter = Counter()
        self.laatst_ontvangen: dict[str, float] = {}   # bak -> time.time()
        self.drift = Counter()
        self.gecensureerd = 0
        self.zeker_gemist = 0      # te vroeg 'leeg' voorspeld (zie docstring)
        self.vorige_status = "ok"

    # ------------------------------------------------------------ invoer
    def bericht_ontvangen(self, bak_id: str, gekoppeld: bool = True):
        """Een bericht doorstond de invoercontrole. Enkel weegschalen met een product
        worden opgevolgd voor 'stil gevallen' (een nieuwe, nog niet gekoppelde niet)."""
        with self._lock:
            self.ontvangen += 1
            if gekoppeld:
                self.laatst_ontvangen[bak_id] = time.time()

    def bericht_geweigerd(self, reden: str, topic: str = ""):
        with self._lock:
            self.geweigerd[reden] += 1
        self.db.bewaar_geweigerd(reden, topic[:80])

    def voorspelling(self, bak_id: str, t: float, pct: float, minuten: float, leeg_t: float, lo_t: float,
                     hi_t: float, baseline_t: float, drukte: float | None, horizon: float):
        """Een nieuwe voorspelling (tijden als seconden sinds epoch, zoals features._ts)."""
        with self._lock:
            self.drift["voorspellingen"] += 1
            if minuten >= horizon:
                self.drift["afgekapt_op_horizon"] += 1
            if drukte is not None and drukte == drukte:   # niet NaN
                if drukte >= 2.0:
                    self.drift["veel_drukker_dan_normaal"] += 1
                if drukte <= 0.4:
                    self.drift["veel_rustiger_dan_normaal"] += 1
            if pct < LAAG_PCT and not self.was_leeg.get(bak_id):
                self.open.setdefault(bak_id, []).append(
                    {"t": t, "dag": int(t // 86400), "pct": pct, "leeg_t": leeg_t, "lo_t": lo_t, "hi_t": hi_t,
                     "baseline_t": baseline_t})
                if len(self.open[bak_id]) > 2000:
                    self.open[bak_id] = self.open[bak_id][-2000:]

    def meting(self, bak_id: str, t: float, pct: float, laatste_bijvulling_t: float | None):
        """Na elke verwerkte meting: is de bak leeg geraakt of bijgevuld?"""
        with self._lock:
            open_ = self.open.get(bak_id, [])
            # nieuwe dag of bijgevuld -> uitkomst van de open voorspellingen is onbekend
            if open_ and open_[0]["dag"] != int(t // 86400):
                self.gecensureerd += len(open_)
                open_.clear()
            if laatste_bijvulling_t is not None and laatste_bijvulling_t != self.bijvulling.get(bak_id):
                self.bijvulling[bak_id] = laatste_bijvulling_t
                if not self.was_leeg.get(bak_id):
                    self.zeker_gemist += sum(1 for v in open_ if v["hi_t"] + 60 < laatste_bijvulling_t - 60)
                self.gecensureerd += len(open_)
                open_.clear()
                self.was_leeg[bak_id] = False
            if pct >= WEER_VOL_PCT:
                self.was_leeg[bak_id] = False
            if pct < LEEG_PCT and not self.was_leeg.get(bak_id):
                self.was_leeg[bak_id] = True
                rijen = [self._fout(bak_id, v, t) for v in open_ if v["t"] <= t]
                open_.clear()
                if rijen:
                    self.db.bewaar_ai_evaluaties(rijen)

    @staticmethod
    def _fout(bak_id: str, v: dict, t_leeg: float) -> tuple:
        fmt = "%Y-%m-%d %H:%M:%S"
        epoch = datetime(1970, 1, 1)

        def open_min(a: float, b: float) -> float:    # afstand in open minuten, zoals het model rekent
            return open_minuten_tussen(min(a, b), max(a, b))

        return (bak_id, (epoch + timedelta(seconds=v["t"])).strftime(fmt),
                (epoch + timedelta(seconds=t_leeg)).strftime(fmt), round(v["pct"], 1),
                round(open_min(v["leeg_t"], t_leeg), 1), round(open_min(v["baseline_t"], t_leeg), 1),
                int(v["lo_t"] - 60 <= t_leeg <= v["hi_t"] + 60))

    def bestelling_geevalueerd(self, datum: str, bak_id: str, verwacht_kg: float, veilig_kg: float,
                               verkocht_kg: float):
        self.db.bewaar_bestel_evaluatie((datum, bak_id, verwacht_kg, veilig_kg, verkocht_kg,
                                         int(veilig_kg >= verkocht_kg)))

    # ----------------------------------------------------------- rapport
    def rapport(self) -> dict:
        leeg = self.db.ai_evaluatie_samenvatting(VENSTER_DAGEN)
        bestel = self.db.bestel_evaluatie_samenvatting(VENSTER_DAGEN)
        mens = self.db.bestelling_samenvatting(VENSTER_DAGEN)
        with self._lock:
            nu = time.time()
            stil = sorted(b for b, t in self.laatst_ontvangen.items() if nu - t > STIL_NA_S)
            dq = {"ontvangen": self.ontvangen, "geweigerd": sum(self.geweigerd.values()),
                  "geweigerd_per_reden": dict(self.geweigerd.most_common()),
                  "stille_weegschalen": stil}
            drift = dict(self.drift)
            gecens = self.gecensureerd
            gemist = self.zeker_gemist
        n = drift.get("voorspellingen", 0)
        drift_pct = {k: round(100 * drift.get(k, 0) / n, 1) if n else None
                     for k in ("afgekapt_op_horizon", "veel_drukker_dan_normaal", "veel_rustiger_dan_normaal")}

        alarmen = []
        s_leeg = self._oordeel_leeg(leeg, alarmen)
        s_bestel = self._oordeel_bestel(bestel, alarmen)
        totaal_berichten = dq["ontvangen"] + dq["geweigerd"]
        s_dq = "ok"
        if totaal_berichten >= 100 and dq["geweigerd"] / totaal_berichten > 0.05:
            s_dq = "alarm"
            alarmen.append(f"{dq['geweigerd']} van {totaal_berichten} berichten geweigerd (>5%): "
                           "defecte weegschaal of iemand die valse berichten stuurt?")
        if stil:
            s_dq = "alarm"
            alarmen.append(f"Weegschaal {', '.join(stil)} stuurt al meer dan {STIL_NA_S} s niets")
        if drift_pct["veel_drukker_dan_normaal"] is not None and n >= 100 and drift_pct["veel_drukker_dan_normaal"] > 20:
            alarmen.append(f"{drift_pct['veel_drukker_dan_normaal']}% van de voorspellingen op een dag die 2x drukker "
                           "is dan normaal: de bestelling is mogelijk te klein (feestdag of actie?)")
            s_dq = max(s_dq, "waarschuwing", key=NIVEAU.get)

        s_mens = "onvoldoende_data"
        if mens["bevestigd"] >= MIN_BEVESTIGD:
            s_mens = "ok"
            if mens["aangepast_pct"] > 0.5:
                s_mens = "waarschuwing"
                top = next(iter(mens["redenen"]), None)
                alarmen.append(f"Medewerkers passen {100 * mens['aangepast_pct']:.0f}% van de bestelvoorstellen aan"
                               + (f" (meest: {top})" if top else "") + ": voorstel of vertrouwen nakijken")

        totaal = max((s_leeg, s_bestel, s_dq, s_mens), key=lambda s: NIVEAU[s])
        self._meld_overgang(totaal, alarmen)
        return {
            "status": totaal, "venster_dagen": VENSTER_DAGEN, "alarmen": alarmen,
            "leeg_model": {**leeg, "status": s_leeg, "gecensureerd": gecens, "zeker_gemist": gemist,
                           "zeker_gemist_pct": round(100 * gemist / (gecens + leeg["n"]), 1) if gecens + leeg["n"] else None,
                           "referentie_test": self.ref_leeg},
            "bestelmodel": {**bestel, "status": s_bestel, "referentie_test": self.ref_bestel},
            "menselijk_toezicht": {**mens, "status": s_mens},
            "datakwaliteit": {**dq, "status": s_dq},
            "drift": {"voorspellingen": n, "pct": drift_pct},
        }

    def _oordeel_leeg(self, s: dict, alarmen: list) -> str:
        ref, refb, refd = (self.ref_leeg["mae_model_min"], self.ref_leeg["mae_baseline_min"],
                           self.ref_leeg["dekking_marge"])
        if s["n"] < MIN_WAARNEMINGEN or s["leeg_momenten"] < MIN_LEEG_MOMENTEN or ref is None:
            return "onvoldoende_data"
        st = "ok"
        if s["mae_model_min"] > 1.5 * ref or (s["dekking_marge"] is not None and s["dekking_marge"] < 0.65):
            st = "alarm"
        elif s["mae_model_min"] > 1.2 * ref or (s["dekking_marge"] is not None and s["dekking_marge"] < 0.75):
            st = "waarschuwing"
        if s["mae_baseline_min"] is not None and s["mae_model_min"] >= s["mae_baseline_min"]:
            st = "alarm"
            alarmen.append("Leeg-model is niet meer beter dan de simpele regel gewicht/verbruik: hertrainen")
        if st != "ok":
            alarmen.append(f"Leeg-model: gemiddeld {s['mae_model_min']:.0f} min fout (test: {ref:.0f}), "
                           f"echt moment binnen marge {100 * (s['dekking_marge'] or 0):.0f}% (test: {100 * (refd or 0):.0f}%)")
        return st

    def _oordeel_bestel(self, s: dict, alarmen: list) -> str:
        if s["dagen"] < MIN_DAGEN:
            return "onvoldoende_data"
        st = "ok"
        if s["volstond"] < 0.60:
            st = "alarm"
        elif s["volstond"] < 0.70:
            st = "waarschuwing"
        if st != "ok":
            ref = self.ref_bestel["volstond"]
            alarmen.append(f"Bestelling volstond op {100 * s['volstond']:.0f}% van de dagen "
                           f"(test: {100 * (ref or 0):.0f}%)")
        return st

    def _meld_overgang(self, status: str, alarmen: list):
        vorige, self.vorige_status = self.vorige_status, status
        if NIVEAU[status] <= NIVEAU.get(vorige, 0):
            return
        log.warning("AI-Ops status %s -> %s: %s", vorige, status, " | ".join(alarmen) or "-")
        if self.webhook and status == "alarm":
            threading.Thread(target=self._stuur_webhook, args=(status, alarmen), daemon=True).start()

    def _stuur_webhook(self, status: str, alarmen: list):
        try:
            body = json.dumps({"text": f"GramIQ AI-Ops {status}: " + " | ".join(alarmen)}).encode()
            req = urllib.request.Request(self.webhook, data=body, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=5).close()  # nosec B310 - schema https gecontroleerd in config.laad
        except Exception as e:  # noqa: BLE001
            log.error("Alarm-webhook mislukt: %s", e)
