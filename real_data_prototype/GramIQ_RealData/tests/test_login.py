"""
Aanmeldpagina: sessiecookie in plaats van HTTP Basic voor het dashboard.

Controleert: juiste en foute aanmelding, cookie-instellingen (HttpOnly, SameSite=Strict,
Secure in productie), afmelden maakt de sessie meteen ongeldig, vervallen sessies,
brute-force-rem, geen session fixation, CSRF op de aanmeldroute, en dat Basic voor
scripts blijft werken.
"""
import json

import pytest
from fastapi.testclient import TestClient

import beveiliging

GEBRUIKER, WACHTWOORD = "winkel", "een-lang-wachtwoord-123"
JSON = {"Content-Type": "application/json"}


@pytest.fixture
def met_login(inst):
    inst.dashboard_gebruiker, inst.dashboard_wachtwoord = GEBRUIKER, WACHTWOORD
    beveiliging._login_fouten = beveiliging.RateLimiter()
    yield inst
    beveiliging._login_fouten = beveiliging.RateLimiter()


@pytest.fixture
def browser(main):
    """Eigen client per test: eigen cookies, zoals een aparte tablet."""
    return TestClient(main.app)


def aanmelden(c, gebruiker=GEBRUIKER, wachtwoord=WACHTWOORD, **headers):
    return c.post("/api/login", content=json.dumps({"gebruiker": gebruiker, "wachtwoord": wachtwoord}),
                  headers={**JSON, **headers})


def test_sessie_zonder_login_vereist(browser, inst):
    inst.dashboard_gebruiker = inst.dashboard_wachtwoord = None
    assert browser.get("/api/sessie").json() == {"login_vereist": False, "aangemeld": True}


def test_aanmelden_geeft_veilige_cookie_en_toegang(browser, met_login):
    assert browser.get("/api/sessie").json() == {"login_vereist": True, "aangemeld": False}
    assert browser.get("/api/bakken").status_code == 401
    r = aanmelden(browser)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "gramiq_sessie=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert "secure" not in cookie                   # demo draait op http://
    assert browser.get("/api/bakken").status_code == 200
    assert browser.get("/api/sessie").json()["aangemeld"] is True


def test_cookie_secure_in_productie(browser, met_login):
    met_login.modus = "productie"
    assert "secure" in aanmelden(browser).headers["set-cookie"].lower()


@pytest.mark.parametrize("gebruiker, ww", [(GEBRUIKER, "fout"), ("admin", WACHTWOORD), ("", ""), (GEBRUIKER, WACHTWOORD + " ")])
def test_foute_aanmelding(browser, met_login, gebruiker, ww):
    r = aanmelden(browser, gebruiker, ww)
    assert r.status_code == 401 and "set-cookie" not in r.headers
    assert r.json()["detail"] == "Gebruikersnaam of wachtwoord klopt niet"   # zelfde melding: verraadt de gebruiker niet


def test_afmelden_maakt_sessie_meteen_ongeldig(browser, met_login):
    aanmelden(browser)
    token = browser.cookies.get("gramiq_sessie")
    assert browser.post("/api/logout", content="{}", headers=JSON).status_code == 200
    assert browser.get("/api/bakken").status_code == 401
    # ook wie het oude token bewaard had (gestolen cookie), komt er niet meer in
    dief = TestClient(browser.app, cookies={"gramiq_sessie": token})
    assert dief.get("/api/bakken").status_code == 401


def test_verzonnen_of_verlopen_token(browser, met_login, monkeypatch):
    assert TestClient(browser.app, cookies={"gramiq_sessie": "verzonnen"}).get("/api/bakken").status_code == 401
    assert TestClient(browser.app, cookies={"gramiq_sessie": "x" * 5000}).get("/api/bakken").status_code == 401
    aanmelden(browser)
    nu = beveiliging.time.monotonic()
    monkeypatch.setattr(beveiliging.time, "monotonic", lambda: nu + beveiliging.SESSIE_DUUR_S + 1)
    assert browser.get("/api/bakken").status_code == 401


def test_nieuw_token_bij_elke_aanmelding(browser, met_login):
    """Geen session fixation: een token dat iemand vooraf in de browser zette, wordt nooit geldig."""
    vooraf = TestClient(browser.app, cookies={"gramiq_sessie": "door-aanvaller-gekozen"})
    r = aanmelden(vooraf)
    nieuw = r.headers["set-cookie"].split("gramiq_sessie=")[1].split(";")[0]
    assert nieuw and nieuw != "door-aanvaller-gekozen"
    assert TestClient(browser.app, cookies={"gramiq_sessie": "door-aanvaller-gekozen"}).get("/api/bakken").status_code == 401


def test_brute_force_wordt_afgeremd(browser, met_login):
    for _ in range(beveiliging.LOGIN_MAX_FOUTEN):
        assert aanmelden(browser, wachtwoord="gok").status_code == 401
    assert aanmelden(browser).status_code == 429       # zelfs met het juiste wachtwoord even niet


def test_aanmelden_vanaf_andere_website_geweigerd(browser, met_login):
    assert aanmelden(browser, Origin="https://kwaadaardig.example").status_code == 403
    r = browser.post("/api/login", data={"gebruiker": GEBRUIKER, "wachtwoord": WACHTWOORD})
    assert r.status_code == 415


@pytest.mark.parametrize("body", ['{"gebruiker": "winkel"}', '{"gebruiker": 1, "wachtwoord": 2}',
                                  '{"gebruiker": "a", "wachtwoord": "b", "rol": "admin"}', "[]"])
def test_aanmelden_strikte_invoer(browser, met_login, body):
    assert browser.post("/api/login", content=body, headers=JSON).status_code == 422


def test_basic_blijft_werken_voor_scripts(browser, met_login):
    import base64
    h = {"Authorization": "Basic " + base64.b64encode(f"{GEBRUIKER}:{WACHTWOORD}".encode()).decode()}
    assert browser.get("/api/status", headers=h).status_code == 200
