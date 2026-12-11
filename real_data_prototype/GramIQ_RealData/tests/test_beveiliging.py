"""
Securitytests HTTP: login, beveiligingsheaders, geen datalekken, docs, CORS, rate limit,
invoercontrole op de API, en de productieconfiguratie die onveilig opstarten weigert.
"""
import base64

import pytest

import config


def basic(gebruiker, ww):
    return {"Authorization": "Basic " + base64.b64encode(f"{gebruiker}:{ww}".encode()).decode()}


@pytest.fixture
def met_login(inst):
    inst.dashboard_gebruiker, inst.dashboard_wachtwoord = "winkel", "een-lang-wachtwoord-123"
    return inst


# ------------------------------------------------------------------ login
@pytest.mark.parametrize("pad", ["/api/status", "/api/bakken", "/api/aiops", "/api/lab/leeg", "/api/database",
                                 "/api/weegschalen", "/api/wijzigingen", "/api/bestelling", "/docs"])
def test_zonder_login_geen_toegang(client, met_login, pad):
    r = client.get(pad)
    assert r.status_code == 401
    assert "www-authenticate" not in r.headers      # geen pop-up van de browser: eigen aanmeldpagina


def test_dashboard_zelf_laadt_zonder_login_maar_zonder_gegevens(client, met_login):
    r = client.get("/")
    assert r.status_code == 200 and "<div id=\"root\">" in r.text
    assert "Broccoli" not in r.text                   # de gegevens komen pas na het aanmelden via de API


@pytest.mark.parametrize("gebruiker, ww", [("winkel", "fout"), ("admin", "een-lang-wachtwoord-123"), ("", ""),
                                            ("winkel", "een-lang-wachtwoord-12")])
def test_fout_wachtwoord_geweigerd(client, met_login, gebruiker, ww):
    assert client.get("/api/status", headers=basic(gebruiker, ww)).status_code == 401


def test_kapotte_auth_header_geeft_401_geen_500(client, met_login):
    for h in ["Basic !!!", "Basic", "Bearer abc", "Basic " + base64.b64encode(b"\xff\xfe").decode()]:
        assert client.get("/api/status", headers={"Authorization": h}).status_code == 401


def test_juiste_login_geeft_toegang(client, met_login):
    assert client.get("/api/status", headers=basic("winkel", "een-lang-wachtwoord-123")).status_code == 200


def test_health_zonder_login_en_zonder_details(client, met_login):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert set(r.json()) == {"status", "database", "mqtt", "ai_model", "uptime_s"}


# ---------------------------------------------------------------- headers
def test_beveiligingsheaders(client):
    for pad in ["/", "/api/status", "/api/health"]:
        h = client.get(pad).headers
        assert h["x-content-type-options"] == "nosniff"
        assert h["x-frame-options"] == "DENY"
        assert h["referrer-policy"] == "no-referrer"
        assert "frame-ancestors 'none'" in h["content-security-policy"]
    csp = client.get("/").headers["content-security-policy"]
    assert "script-src 'self';" in csp and "http" not in csp      # geen externe bronnen (Google Fonts e.d.)
    assert client.get("/api/status").headers["cache-control"] == "no-store"


def test_geen_cors_wildcard(client):
    r = client.get("/api/status", headers={"Origin": "https://kwaadaardig.example"})
    assert "access-control-allow-origin" not in r.headers


# ------------------------------------------------------------- datalekken
@pytest.mark.parametrize("pad", ["/api/status", "/api/database", "/api/health", "/api/weegschalen"])
def test_geen_paden_of_gebruikersnamen_in_antwoorden(client, pad):
    import getpass
    tekst = client.get(pad).text
    assert ":\\\\" not in tekst and "C:/" not in tekst and "/home/" not in tekst and "Users" not in tekst
    gebruiker = getpass.getuser()
    if len(gebruiker) >= 4:
        assert gebruiker.lower() not in tekst.lower()


def test_status_toont_geen_wachtwoorden(client, inst):
    inst.mqtt_gebruiker, inst.mqtt_wachtwoord = "backend", "geheim-wachtwoord-xyz"
    assert "geheim-wachtwoord-xyz" not in client.get("/api/status").text


# ------------------------------------------------------------------- docs
def test_docs_uit_in_productie(client, inst):
    inst.docs = False
    for pad in ["/docs", "/redoc", "/openapi.json"]:
        assert client.get(pad).status_code == 404


def test_docs_aan_in_demo(client, inst):
    inst.docs = True
    assert client.get("/openapi.json").status_code == 200


# ------------------------------------------------------------- rate limit
def test_rate_limit(main, inst):
    from fastapi.testclient import TestClient
    eigen = TestClient(main.app, client=("10.20.30.40", 50000))   # eigen IP: telt los van de andere tests
    inst.rate_limit_per_min = 5
    codes = [eigen.get("/api/status").status_code for _ in range(8)]
    assert codes[:5] == [200] * 5 and codes[5:] == [429] * 3
    andere = TestClient(main.app, client=("10.20.30.41", 50000))
    assert andere.get("/api/status").status_code == 200           # per IP, niet globaal
    inst.rate_limit_per_min = 0
    assert eigen.get("/api/status").status_code == 200


def test_health_valt_niet_onder_rate_limit(client, inst):
    inst.rate_limit_per_min = 1
    assert all(client.get("/api/health").status_code == 200 for _ in range(5))


# --------------------------------------------------- invoercontrole op API
@pytest.mark.parametrize("pad", [
    "/api/historiek/../../etc", "/api/historiek/abc", "/api/metingen/01?van=1;DROP TABLE metingen",
    "/api/metingen/01?limiet=-5", "/api/metingen/01?limiet=99999999", "/api/historiek/01?uren=-1",
    "/api/lab/leeg?tijd=abc", "/api/lab/leeg?tijd=" + "9" * 50, "/api/lab/leeg?kg=-1", "/api/lab/leeg?kg=NaN",
    "/api/lab/leeg?bak=../01", "/api/lab/leeg?drukte=1000", "/api/lab/bestelling?datum=morgen",
    "/api/lab/bestelling?product=abc",
])
def test_foute_invoer_geeft_4xx_nooit_500(client, pad):
    r = client.get(pad)
    assert 400 <= r.status_code < 500, (pad, r.status_code, r.text[:200])


def test_sql_injectie_via_datum_onmogelijk(client, main):
    """Parameters gaan via ? naar SQLite, maar het formaat wordt ook al vooraf gecontroleerd."""
    r = client.get("/api/metingen/01", params={"van": "2023-01-01' OR '1'='1"})
    assert r.status_code == 422
    assert main.db.integriteit() == "ok"


# ------------------------------------------------------- productieconfig
def test_productie_weigert_onveilige_config(monkeypatch):
    for k in ["GRAMIQ_DASHBOARD_GEBRUIKER", "GRAMIQ_DASHBOARD_WACHTWOORD", "MQTT_GEBRUIKER", "MQTT_WACHTWOORD",
              "MQTT_TLS", "GRAMIQ_DOCS"]:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GRAMIQ_MODUS", "productie")
    with pytest.raises(config.OngeldigeInstelling) as e:
        config.laad()
    assert "GRAMIQ_DASHBOARD_WACHTWOORD" in str(e.value) and "MQTT_GEBRUIKER" in str(e.value)


def test_productie_weigert_kort_wachtwoord_en_cors_wildcard(monkeypatch):
    monkeypatch.setenv("GRAMIQ_MODUS", "productie")
    monkeypatch.setenv("GRAMIQ_DASHBOARD_GEBRUIKER", "winkel")
    monkeypatch.setenv("GRAMIQ_DASHBOARD_WACHTWOORD", "kort")
    monkeypatch.setenv("MQTT_GEBRUIKER", "backend")
    monkeypatch.setenv("MQTT_WACHTWOORD", "x" * 20)
    monkeypatch.setenv("GRAMIQ_CORS_ORIGINS", "*")
    with pytest.raises(config.OngeldigeInstelling) as e:
        config.laad()
    assert "12 tekens" in str(e.value) and "*" in str(e.value)


def test_veilige_productieconfig_start(monkeypatch):
    monkeypatch.setenv("GRAMIQ_MODUS", "productie")
    monkeypatch.setenv("GRAMIQ_DASHBOARD_GEBRUIKER", "winkel")
    monkeypatch.setenv("GRAMIQ_DASHBOARD_WACHTWOORD", "een-lang-wachtwoord-123")
    monkeypatch.setenv("MQTT_GEBRUIKER", "backend")
    monkeypatch.setenv("MQTT_WACHTWOORD", "x" * 20)
    monkeypatch.delenv("GRAMIQ_CORS_ORIGINS", raising=False)
    monkeypatch.delenv("GRAMIQ_DOCS", raising=False)
    monkeypatch.delenv("MQTT_TLS", raising=False)
    i = config.laad()
    assert i.productie and i.mqtt_tls and not i.docs and i.tijdcontrole and i.mqtt_poort == 8883


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://x.example/a", "javascript:alert(1)"])
def test_alarm_webhook_enkel_https(monkeypatch, url):
    monkeypatch.setenv("GRAMIQ_MODUS", "demo")
    monkeypatch.setenv("GRAMIQ_ALARM_WEBHOOK", url)
    with pytest.raises(config.OngeldigeInstelling):
        config.laad()
