"""
Regressietests: dezelfde invoer moet dezelfde AI-uitvoer blijven geven.

* De voorspellingen voor vaste scenario's worden vergeleken met een momentopname
  (tests/regressie_snapshot.json). Na een BEWUSTE wijziging (hertraind model, nieuwe
  features) maak je een nieuwe momentopname:  python -m pytest --nieuwe-snapshot
  en leg je in de commit uit waarom de cijfers veranderden.
* De kwaliteitsdrempels uit het testrapport mogen nooit verslechteren (go/no-go bij hertrainen):
  het model moet beter blijven dan de simpele regel.
* De API-contracten (velden die het dashboard gebruikt) blijven bestaan.
"""
import json
import os

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HIER, "regressie_snapshot.json")

LEEG_SCENARIOS = [
    {"bak": "01", "kg": 6.0, "tijd": "14:00", "weekdag": 5, "drukte": 1.0},
    {"bak": "01", "kg": 2.0, "tijd": "10:00", "weekdag": 0, "drukte": 3.0},
    {"bak": "02", "kg": 3.75, "tijd": "21:30", "weekdag": 2, "drukte": 1.0},
    {"bak": "03", "kg": 1.0, "tijd": "17:45", "weekdag": 4, "drukte": 1.5},
    {"bak": "04", "kg": 10.0, "tijd": "09:15", "weekdag": 6, "drukte": 0.5},
]
BESTEL_SCENARIOS = [("01", "2023-06-03"), ("02", "2023-01-20"), ("03", "2023-03-15"), ("04", "2022-11-11")]


@pytest.fixture(scope="module")
def uitvoer(client, main):
    out = {"leeg": [], "bestelling": []}
    for s in LEEG_SCENARIOS:
        r = client.get("/api/lab/leeg", params=s).json()
        out["leeg"].append({"invoer": s, **{k: r["voorspelling"][k] for k in ("minuten", "minuten_min", "minuten_max")},
                            "baseline_min": r["baseline_min"], "status": r["status"]})
    for bak, datum in BESTEL_SCENARIOS:
        code = main.PRODUCTEN[bak]["item_code"]
        r = client.get("/api/lab/bestelling", params={"product": code, "datum": datum}).json()
        out["bestelling"].append({"bak": bak, "datum": datum, **{k: r[k] for k in ("verwacht_kg", "veilig_kg", "bestel_kg")}})
    return out


def test_voorspellingen_gelijk_aan_momentopname(uitvoer, request):
    if request.config.getoption("--nieuwe-snapshot") or not os.path.exists(SNAPSHOT):
        with open(SNAPSHOT, "w", encoding="utf-8") as f:
            json.dump(uitvoer, f, indent=2, ensure_ascii=False)
        pytest.skip("Nieuwe momentopname geschreven; controleer en commit tests/regressie_snapshot.json")
    with open(SNAPSHOT, encoding="utf-8") as f:
        verwacht = json.load(f)
    for soort in ("leeg", "bestelling"):
        for nu, toen in zip(uitvoer[soort], verwacht[soort]):
            for k, v in toen.items():
                if isinstance(v, float):
                    assert nu[k] == pytest.approx(v, abs=0.15), (soort, toen, k)
                else:
                    assert nu[k] == v, (soort, toen, k)


def test_model_beter_dan_simpele_regel(main):
    """Go/no-go-drempel bij elk hertrainen (zie productie/AIOPS.md)."""
    test = main.RAPPORT["Test (jan-jun 2023)"]
    assert test["MAE_model_bak_laag"] < test["MAE_baseline_bak_laag"]
    assert test["MAE_model_min"] < test["MAE_baseline_min"]
    assert test["dekking_marge"] >= 0.75
    best = main.BESTEL["rapport"]["test (jan-jun 2023)"]["alle_producten"]
    assert best["MAE_model_kg"] < best["MAE_vorige_week_kg"]
    assert best["genoeg_met_bestelling"] >= 0.70


def test_api_contract_dashboard(client, main):
    """Velden die frontend/src/App.jsx gebruikt. Verdwijnt er één, dan breekt het dashboard."""
    main.verwerk_bericht("gramiq/weegschaal/04", json.dumps(
        {"bak_id": "04", "gewicht_gram": 9000.0, "timestamp": "2023-06-02 09:00:00"}).encode())
    bak = client.get("/api/bakken").json()["04"]
    assert {"bak_id", "product", "gewicht_ruw_gram", "gewicht_gram", "pct_vol", "stuks", "capaciteit_gram",
            "timestamp", "status"} <= set(bak)
    status = client.get("/api/status").json()
    assert {"status", "ai_model", "bestelmodel", "mqtt", "simulatietijd"} <= set(status)
    best = client.get("/api/bestelling").json()
    assert best["beschikbaar"] is True and {"datum", "bakken", "kwantiel"} <= set(best)
    assert {"geladen", "rapport"} <= set(client.get("/api/model").json())

