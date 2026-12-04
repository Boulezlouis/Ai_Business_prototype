"""
Securitytest invoer: elk soort fout bericht wordt geweigerd met een reden en
laat de backend nooit crashen (bevinding uit het testrapport fase 1: een leeg,
negatief of tekstgewicht liet de API crashen).
"""
import json
import math
from datetime import datetime

import pytest

from validatie import OngeldigBericht, valideer

TOPIC = "gramiq/weegschaal/01"
GOED = {"bak_id": "01", "gewicht_gram": 5234.5, "timestamp": "2023-06-01 10:00:00"}


def bericht(**wijzig):
    d = dict(GOED, **wijzig)
    return json.dumps({k: v for k, v in d.items() if v is not ...}).encode()


def test_geldig_bericht():
    m = valideer(TOPIC, bericht())
    assert (m.bak_id, m.gewicht_gram, m.timestamp) == ("01", 5234.5, "2023-06-01 10:00:00")


def test_bak_id_als_getal_en_zonder_voorloopnul():
    assert valideer("gramiq/weegschaal/1", bericht(bak_id=1)).bak_id == "01"


@pytest.mark.parametrize("payload, reden", [
    (b"", "geen_json"),
    (b"niet json", "geen_json"),
    (b"\xff\xfe", "geen_json"),
    (b"[1, 2]", "geen_object"),
    (b"42", "geen_object"),
    (bericht(gewicht_gram="abc"), "gewicht_geen_getal"),
    (bericht(gewicht_gram=""), "gewicht_geen_getal"),
    (bericht(gewicht_gram=None), "gewicht_geen_getal"),
    (bericht(gewicht_gram=True), "gewicht_geen_getal"),
    (bericht(gewicht_gram=[1]), "gewicht_geen_getal"),
    (bericht(gewicht_gram=...), "gewicht_geen_getal"),
    (b'{"bak_id":"01","gewicht_gram":NaN,"timestamp":"2023-06-01 10:00:00"}', "gewicht_niet_eindig"),
    (b'{"bak_id":"01","gewicht_gram":Infinity,"timestamp":"2023-06-01 10:00:00"}', "gewicht_niet_eindig"),
    (bericht(gewicht_gram=-5000), "gewicht_buiten_bereik"),
    (bericht(gewicht_gram=10 ** 9), "gewicht_buiten_bereik"),
    (bericht(bak_id=...), "bak_id_ongeldig"),
    (bericht(bak_id=""), "bak_id_ongeldig"),
    (bericht(bak_id="01; DROP TABLE metingen"), "bak_id_ongeldig"),
    (bericht(bak_id="../../etc"), "bak_id_ongeldig"),
    (bericht(bak_id=True), "bak_id_ongeldig"),
    (bericht(bak_id="02"), "topic_bak_verschilt"),
    (bericht(timestamp=...), "tijdstip_ongeldig"),
    (bericht(timestamp="gisteren"), "tijdstip_ongeldig"),
    (bericht(timestamp="2023-13-45 10:00:00"), "tijdstip_ongeldig"),
    (bericht(timestamp=1685613600), "tijdstip_ongeldig"),
    (b"{" + b'"x":' + b"1" * 5000 + b"}", "te_groot"),
])
def test_ongeldige_berichten_worden_geweigerd(payload, reden):
    with pytest.raises(OngeldigBericht) as e:
        valideer(TOPIC, payload)
    assert e.value.reden == reden


def test_topic_buiten_gramiq_wordt_geweigerd():
    with pytest.raises(OngeldigBericht) as e:
        valideer("ander/topic/01", bericht())
    assert e.value.reden == "topic_ongeldig"


def test_tijdcontrole_in_productie():
    nu = datetime(2023, 6, 1, 10, 0, 0)
    valideer(TOPIC, bericht(timestamp="2023-06-01 10:04:00"), nu=nu)            # 4 min klokverschil: ok
    valideer(TOPIC, bericht(timestamp="2023-05-31 12:00:00"), nu=nu)            # gebufferd na wifi-uitval: ok
    for ts, reden in [("2023-06-01 10:30:00", "tijdstip_toekomst"), ("2023-05-29 10:00:00", "tijdstip_te_oud")]:
        with pytest.raises(OngeldigBericht) as e:
            valideer(TOPIC, bericht(timestamp=ts), nu=nu)
        assert e.value.reden == reden


@pytest.mark.parametrize("payload", [
    b"", b"null", b"{}", b'{"bak_id": null}', bericht(gewicht_gram="12kg"), bericht(gewicht_gram=-1e12),
    b'{"bak_id":"01","gewicht_gram":NaN,"timestamp":"2023-06-01 10:00:00"}', bericht(bak_id="999999"),
])
def test_backend_crasht_nooit_op_fout_bericht(main, client, payload):
    """Regressie voor de crash uit fase 1: na een fout bericht blijft de API gewoon werken."""
    voor = sum(main.MONITOR.geweigerd.values())
    assert main.verwerk_bericht(TOPIC, payload) is False
    assert sum(main.MONITOR.geweigerd.values()) == voor + 1
    assert client.get("/api/bakken").status_code == 200
    assert client.get("/api/status").status_code == 200


def test_geweigerd_bericht_verandert_niets(main, client):
    main.verwerk_bericht(TOPIC, bericht(timestamp="2023-06-01 09:00:00", gewicht_gram=8000.0))
    main.db.wacht_tot_geschreven()
    voor = client.get("/api/bakken").json()["01"]["gewicht_ruw_gram"]
    main.verwerk_bericht(TOPIC, bericht(timestamp="2023-06-01 09:00:10", gewicht_gram=-99999))
    main.verwerk_bericht(TOPIC, bericht(timestamp="2023-06-01 09:00:20", gewicht_gram="leeg"))
    assert client.get("/api/bakken").json()["01"]["gewicht_ruw_gram"] == voor
    assert not math.isnan(voor)


def test_replay_van_oud_bericht_geweigerd_in_productie(main, inst):
    inst.modus = "productie"
    main.verwerk_bericht(TOPIC, bericht(timestamp="2023-06-01 09:10:00", gewicht_gram=7000.0))
    voor = main.MONITOR.geweigerd["tijdstip_achteruit"]
    assert main.verwerk_bericht(TOPIC, bericht(timestamp="2023-06-01 08:00:00", gewicht_gram=1.0)) is False
    assert main.MONITOR.geweigerd["tijdstip_achteruit"] == voor + 1
