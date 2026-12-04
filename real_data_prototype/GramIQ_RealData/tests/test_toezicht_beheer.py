"""
Menselijk toezicht en beheer: een medewerker bevestigt of past het bestelvoorstel aan,
de beheerder koppelt weegschalen aan producten. Plus de beveiliging van die schrijfroutes:
CSRF, strikte invoer, beheerderscode (least privilege) en brute-force-rem.
"""
import json

import pytest

import beveiliging
import config

JSON = {"Content-Type": "application/json"}


@pytest.fixture(autouse=True)
def schone_rem():
    """Elke test begint met een lege teller voor foute beheerderscodes."""
    beveiliging._beheer_fouten = beveiliging.RateLimiter()
    yield
    beveiliging._beheer_fouten = beveiliging.RateLimiter()


def meting(main, bak, gram, ts):
    assert main.verwerk_bericht(f"gramiq/weegschaal/{bak}", json.dumps(
        {"bak_id": bak, "gewicht_gram": gram, "timestamp": ts}).encode())


def nu(client):
    return client.get("/api/status").json()["simulatietijd"] or "2023-06-02 10:00:00"


@pytest.fixture
def voorstel(client, main):
    """(bak, voorgestelde kg) van een bak met een bestelvoorstel vandaag."""
    meting(main, "01", 8000.0, max(nu(client), "2023-06-02 10:00:00"))
    best = client.get("/api/bestelling").json()
    bak, b = next(iter(best["bakken"].items()))
    return bak, b["bestel_kg"]


def post(client, pad, body, **extra):
    return client.post(pad, content=json.dumps(body), headers={**JSON, **extra.pop("headers", {})}, **extra)


def put(client, pad, body, headers=None):
    return client.put(pad, content=json.dumps(body), headers={**JSON, **(headers or {})})


# ------------------------------------------------------------ bevestigen
def test_voorstel_bevestigen(client, voorstel):
    bak, kg = voorstel
    r = post(client, f"/api/bestelling/{bak}", {"besteld_kg": kg})
    assert r.status_code == 200, r.text
    assert r.json()["voorstel_kg"] == kg and r.json()["reden"] is None
    b = client.get("/api/bestelling").json()["bakken"][bak]["bevestigd"]
    assert b["besteld_kg"] == kg


def test_grote_afwijking_vraagt_een_reden(client, voorstel):
    bak, kg = voorstel
    r = post(client, f"/api/bestelling/{bak}", {"besteld_kg": kg + 20})
    assert r.status_code == 422 and "reden" in r.json()["detail"]
    r = post(client, f"/api/bestelling/{bak}", {"besteld_kg": kg + 20, "reden": "feestdag_of_actie"})
    assert r.status_code == 200
    assert client.get("/api/bestelling").json()["bakken"][bak]["bevestigd"]["reden"] == "feestdag_of_actie"


def test_kleine_afwijking_mag_zonder_reden(client, voorstel):
    bak, kg = voorstel
    assert post(client, f"/api/bestelling/{bak}", {"besteld_kg": kg + 0.3}).status_code == 200


@pytest.mark.parametrize("body", [
    {"besteld_kg": -1}, {"besteld_kg": 5000}, {"besteld_kg": "veel"}, {}, {"besteld_kg": 5, "reden": "mijn collega Jan"},
    {"besteld_kg": 5, "extra": 1}, {"besteld_kg": 5, "reden": None, "bak_id": "02"},
])
def test_bevestigen_strikte_invoer(client, voorstel, body):
    assert post(client, f"/api/bestelling/{voorstel[0]}", body).status_code == 422


def test_nan_en_oneindig_geweigerd(client, voorstel):
    for waarde in ("NaN", "Infinity"):
        r = client.post(f"/api/bestelling/{voorstel[0]}", content=f'{{"besteld_kg": {waarde}}}', headers=JSON)
        assert r.status_code == 422


def test_bak_zonder_voorstel(client, voorstel):
    assert post(client, "/api/bestelling/999", {"besteld_kg": 1}).status_code == 404
    assert post(client, "/api/bestelling/../x", {"besteld_kg": 1}).status_code in (404, 405, 422)


def test_aiops_toont_menselijk_toezicht(client, voorstel):
    post(client, f"/api/bestelling/{voorstel[0]}", {"besteld_kg": voorstel[1]})
    m = client.get("/api/aiops").json()["menselijk_toezicht"]
    assert m["bevestigd"] >= 1 and {"aangepast_pct", "redenen", "status"} <= set(m)


def test_reden_is_vaste_lijst_zonder_vrije_tekst(client, voorstel):
    """Privacy: geen veld waar een naam of opmerking over een collega in kan."""
    redenen = client.get("/api/bestelling").json()["redenen"]
    assert "ander" in redenen and all(k.isascii() and " " not in k for k in redenen)


# ----------------------------------------------------------------- CSRF
def test_andere_website_kan_niet_bestellen(client, voorstel):
    pad = f"/api/bestelling/{voorstel[0]}"
    assert post(client, pad, {"besteld_kg": 1}, headers={"Origin": "https://kwaadaardig.example"}).status_code == 403
    assert post(client, pad, {"besteld_kg": 1}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert post(client, pad, {"besteld_kg": 1}, headers={"Origin": "null"}).status_code == 403
    # een HTML-formulier op een andere site kan enkel form-data sturen, geen JSON
    r = client.post(pad, data={"besteld_kg": "1"})
    assert r.status_code == 415


def test_eigen_dashboard_mag_wel(client, voorstel):
    r = post(client, f"/api/bestelling/{voorstel[0]}", {"besteld_kg": voorstel[1]},
             headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 200


def test_te_groot_verzoek(client, voorstel):
    r = client.post(f"/api/bestelling/{voorstel[0]}", content=b'{"besteld_kg": 1, "x": "' + b"a" * 10000 + b'"}',
                    headers=JSON)
    assert r.status_code == 413


def test_bevestigen_vraagt_login(client, inst, voorstel):
    inst.dashboard_gebruiker, inst.dashboard_wachtwoord = "winkel", "een-lang-wachtwoord-123"
    assert post(client, f"/api/bestelling/{voorstel[0]}", {"besteld_kg": 1}).status_code == 401


# -------------------------------------------------------------- beheer
@pytest.fixture
def nieuwe_weegschaal(client, main):
    """Weegschaal 77 meldt zich (nog zonder product); na de test weer ontkoppeld."""
    meting(main, "77", 6000.0, nu(client))
    assert any(w["id"] == "77" and w["product_id"] is None for w in client.get("/api/weegschalen").json())
    yield "77"
    put(client, "/api/weegschalen/77", {"product_id": None})


def test_weegschaal_koppelen_aan_product(client, main, nieuwe_weegschaal):
    assert "77" not in client.get("/api/bakken").json()
    r = put(client, "/api/weegschalen/77", {"product_id": 1, "naam": "Bak 77 (proef)"})
    assert r.status_code == 200 and r.json()["product_naam"] == "Broccoli"
    meting(main, "77", 6000.0, nu(client))
    assert client.get("/api/bakken").json()["77"]["product"] == "Broccoli"
    log = client.get("/api/wijzigingen").json()
    assert log[0]["actie"] == "weegschaal_gewijzigd" and '"77"' in log[0]["details"]


def test_product_toevoegen_en_koppelen(client, main, nieuwe_weegschaal):
    r = post(client, "/api/producten", {"naam": "Witloof (test)", "stuk_gewicht_gram": 120, "capaciteit_gram": 8000})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["ai_code"] is None and r.json()["kassa_code"] is None
    assert post(client, "/api/producten", {"naam": "Witloof (test)", "stuk_gewicht_gram": 1,
                                            "capaciteit_gram": 1}).status_code == 409
    assert put(client, "/api/weegschalen/77", {"product_id": pid}).status_code == 200
    meting(main, "77", 4000.0, nu(client))
    assert client.get("/api/bakken").json()["77"]["product"] == "Witloof (test)"
    assert "77" not in client.get("/api/bestelling").json()["bakken"]   # geen kassacode = geen voorstel


@pytest.mark.parametrize("body", [
    {"naam": "<script>alert(1)</script>", "stuk_gewicht_gram": 1, "capaciteit_gram": 1},
    {"naam": "x'; DROP TABLE producten;--", "stuk_gewicht_gram": 1, "capaciteit_gram": 1},
    {"naam": "Prei", "stuk_gewicht_gram": 0, "capaciteit_gram": 1},
    {"naam": "Prei", "stuk_gewicht_gram": 1, "capaciteit_gram": 10**9},
    {"naam": "", "stuk_gewicht_gram": 1, "capaciteit_gram": 1},
    {"naam": "Prei", "stuk_gewicht_gram": 1, "capaciteit_gram": 1, "ai_code": 0},
])
def test_product_strikte_invoer(client, body):
    assert post(client, "/api/producten", body).status_code == 422


def test_weegschaal_fouten(client, nieuwe_weegschaal):
    assert put(client, "/api/weegschalen/77", {"product_id": 99999}).status_code == 404
    assert put(client, "/api/weegschalen/555", {"actief": False}).status_code == 404
    assert put(client, "/api/weegschalen/77", {}).status_code == 422
    assert put(client, "/api/weegschalen/77", {"tarra_gram": 10**7}).status_code == 422
    assert put(client, "/api/weegschalen/77", {"id": "01"}).status_code == 422     # geen mass assignment


def test_beheer_vraagt_beheerderscode(client, inst, nieuwe_weegschaal):
    inst.beheer_wachtwoord = "beheer-code-1234567"
    assert put(client, "/api/weegschalen/77", {"actief": True}).status_code == 403
    assert put(client, "/api/weegschalen/77", {"actief": True}, {"X-GramIQ-Beheer": "fout"}).status_code == 403
    assert put(client, "/api/weegschalen/77", {"actief": True},
               {"X-GramIQ-Beheer": "beheer-code-1234567"}).status_code == 200
    # medewerkers (gewone login, geen code) kunnen wel nog bestellingen bevestigen: aparte rechten
    assert post(client, "/api/producten", {"naam": "Prei", "stuk_gewicht_gram": 1,
                                            "capaciteit_gram": 1}).status_code == 403


def test_brute_force_op_beheerderscode_wordt_afgeremd(client, inst, nieuwe_weegschaal):
    inst.beheer_wachtwoord = "beheer-code-1234567"
    for _ in range(beveiliging.BEHEER_MAX_FOUTEN):
        assert put(client, "/api/weegschalen/77", {"actief": True}, {"X-GramIQ-Beheer": "gok"}).status_code == 403
    # daarna zelfs met de juiste code even niet meer
    assert put(client, "/api/weegschalen/77", {"actief": True},
               {"X-GramIQ-Beheer": "beheer-code-1234567"}).status_code == 429


def test_productie_zonder_beheerderscode_is_beheer_uit(client, inst, nieuwe_weegschaal):
    inst.modus, inst.beheer_wachtwoord = "productie", None
    r = put(client, "/api/weegschalen/77", {"actief": True})
    assert r.status_code == 403 and "uitgeschakeld" in r.json()["detail"]


def test_configuratie_beheerderscode(monkeypatch):
    for k, v in {"GRAMIQ_MODUS": "productie", "GRAMIQ_DASHBOARD_GEBRUIKER": "winkel",
                 "GRAMIQ_DASHBOARD_WACHTWOORD": "een-lang-wachtwoord-123", "MQTT_GEBRUIKER": "backend",
                 "MQTT_WACHTWOORD": "x", "MQTT_TLS": "1", "GRAMIQ_DOCS": "0"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("GRAMIQ_BEHEER_WACHTWOORD", "kort")
    with pytest.raises(config.OngeldigeInstelling, match="BEHEER"):
        config.laad()
    monkeypatch.setenv("GRAMIQ_BEHEER_WACHTWOORD", "een-lang-wachtwoord-123")
    with pytest.raises(config.OngeldigeInstelling, match="niet gelijk"):
        config.laad()
    monkeypatch.setenv("GRAMIQ_BEHEER_WACHTWOORD", "een-ander-lang-wachtwoord")
    assert config.laad().beheer_wachtwoord == "een-ander-lang-wachtwoord"

