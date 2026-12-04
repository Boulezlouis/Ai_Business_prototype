"""
AI-Ops: de monitor rekent de fout van voorspellingen juist uit, censureert bij bijvullen,
en slaat alarm als de kwaliteit zakt. Synthetische scenario's met gekende uitkomst.
"""
import os
import tempfile
from datetime import datetime

import pytest

from aiops import AiMonitor
from database import Database
from weegschaal_model import _ts

REF_LEEG = {"MAE_model_bak_laag": 50.0, "MAE_baseline_bak_laag": 80.0, "dekking_marge": 0.84}
REF_BESTEL = {"genoeg_met_bestelling": 0.78, "MAE_model_kg": 4.7}


@pytest.fixture
def mon():
    db = Database(os.path.join(tempfile.mkdtemp(), "aiops.db"), flush_interval=0.05)
    m = AiMonitor(db, REF_LEEG, REF_BESTEL)
    yield m
    db.sluit()


def t(uur, minuut=0, dag=5):
    return _ts(datetime(2023, 6, dag, uur, minuut))


def voorspel(mon, bak, nu, pct, leeg_over_min, baseline_over_min, marge=30):
    mon.voorspelling(bak, nu, pct, leeg_over_min, nu + leeg_over_min * 60, nu + (leeg_over_min - marge) * 60,
                     nu + (leeg_over_min + marge) * 60, nu + baseline_over_min * 60, 1.0, 600)


def test_fout_wordt_juist_berekend(mon):
    # om 14:00 (20%) zegt de AI: leeg om 15:00; de simpele regel zegt 16:00. Echt leeg om 15:10.
    voorspel(mon, "01", t(14), 20, 60, 120)
    mon.meting("01", t(14, 30), 10, None)
    mon.meting("01", t(15, 10), 2, None)
    mon.db.wacht_tot_geschreven()
    s = mon.db.ai_evaluatie_samenvatting(7)
    assert s["n"] == 1 and s["mae_model_min"] == 10.0 and s["mae_baseline_min"] == 50.0
    assert s["dekking_marge"] == 1.0


def test_fout_in_open_minuten_nacht_telt_niet(mon):
    # om 21:30 zegt de AI 'nog 60 open minuten' = morgen 09:30; echt leeg morgen 09:40 -> 10 min fout
    nu = t(21, 30)
    leeg_volgens_ai = t(9, 30, dag=6)
    mon.voorspelling("01", nu, 20, 60, leeg_volgens_ai, leeg_volgens_ai, leeg_volgens_ai, leeg_volgens_ai, 1.0, 600)
    rij = mon._fout("01", mon.open["01"][0], t(9, 40, dag=6))
    assert rij[4] == 10.0


def test_bijvullen_censureert(mon):
    voorspel(mon, "02", t(14), 20, 60, 90)
    mon.meting("02", t(14, 20), 15, None)
    mon.meting("02", t(14, 40), 90, t(14, 40))     # bijgevuld voor hij leeg was
    mon.meting("02", t(18), 1, t(14, 40))          # later leeg: hoort bij een nieuwe cyclus
    mon.db.wacht_tot_geschreven()
    assert mon.db.ai_evaluatie_samenvatting(7)["n"] == 0
    assert mon.gecensureerd == 1


def test_zeker_gemist_als_bovengrens_voorbij_en_niet_leeg(mon):
    voorspel(mon, "03", t(14), 20, 30, 60, marge=10)   # leeg uiterlijk 14:40
    mon.meting("03", t(16), 50, t(16))                  # om 16:00 bijgevuld, nooit leeg geweest
    assert mon.zeker_gemist == 1


def test_alarm_bij_slechte_kwaliteit(mon):
    for dag in range(1, 8):          # elke dag: AI 120 min fout, simpele regel 30 min, buiten marge
        nu = t(12, dag=dag)
        mon.meting("01", nu - 60, 50, None)      # 's ochtends weer vol genoeg
        voorspel(mon, "01", nu, 20, 180, 90, marge=10)
        for i in range(5):
            voorspel(mon, "01", nu + i * 60, 20, 180, 90, marge=10)
        mon.meting("01", nu + 60 * 60, 2, None)
    mon.db.wacht_tot_geschreven()
    r = mon.rapport()
    assert r["leeg_model"]["status"] == "alarm"
    assert r["status"] == "alarm"
    assert any("simpele regel" in a for a in r["alarmen"])


def test_onvoldoende_data_geeft_geen_vals_alarm(mon):
    voorspel(mon, "01", t(14), 20, 600, 600)
    mon.meting("01", t(14, 5), 1, None)
    mon.db.wacht_tot_geschreven()
    assert mon.rapport()["leeg_model"]["status"] == "onvoldoende_data"


def test_bestelling_alarm_als_ze_te_vaak_niet_volstond(mon):
    for dag in range(1, 11):
        for bak in ("01", "02"):
            mon.bestelling_geevalueerd(f"2023-01-{dag:02d}", bak, 20, 25, 40 if dag <= 6 else 10)
    mon.db.wacht_tot_geschreven()
    r = mon.rapport()
    assert r["bestelmodel"]["volstond"] < 0.6
    assert r["bestelmodel"]["status"] == "alarm"


def test_datakwaliteit_alarm_bij_veel_geweigerde_berichten(mon):
    for _ in range(90):
        mon.bericht_ontvangen("01")
    for _ in range(20):
        mon.bericht_geweigerd("gewicht_geen_getal", "gramiq/weegschaal/01")
    r = mon.rapport()
    assert r["datakwaliteit"]["status"] == "alarm"
    assert r["datakwaliteit"]["geweigerd_per_reden"] == {"gewicht_geen_getal": 20}


def test_stille_weegschaal(mon, monkeypatch):
    import aiops
    mon.bericht_ontvangen("04")
    monkeypatch.setattr(aiops.time, "time", lambda: mon.laatst_ontvangen["04"] + 600)
    assert mon.rapport()["datakwaliteit"]["stille_weegschalen"] == ["04"]


def test_aiops_endpoint(client):
    r = client.get("/api/aiops")
    assert r.status_code == 200
    assert {"status", "leeg_model", "bestelmodel", "datakwaliteit", "drift", "alarmen"} <= set(r.json())
