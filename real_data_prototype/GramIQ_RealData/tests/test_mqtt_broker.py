"""
Securitytests MQTT: login verplicht, rechten per gebruiker (een weegschaal kan niet
in naam van een andere bak sturen), te grote pakketten geweigerd.
Draait de ingebouwde broker op een vrije poort, met echte paho-klanten.
"""
import asyncio
import socket
import threading
import time

import paho.mqtt.client as mqtt
import pytest

import mqtt_broker
from mqtt_broker import mag_abonneren, mag_publiceren

GEBRUIKERS = {"backend": "ww-backend-123", "simulator": "ww-sim-123", "weegschaal-01": "ww-w01-123"}


@pytest.fixture(scope="module")
def poort():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
    lus = asyncio.new_event_loop()

    def draai():
        asyncio.set_event_loop(lus)
        broker = mqtt_broker.Broker(stil=True, gebruikers=GEBRUIKERS)
        server = lus.run_until_complete(asyncio.start_server(broker.behandel, "127.0.0.1", p))
        lus.run_until_complete(server.serve_forever())

    threading.Thread(target=draai, daemon=True).start()
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", p), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield p


def verbind(poort, gebruiker=None, ww=None):
    """Geeft (client, connack_code) terug."""
    resultaat = {}
    c = mqtt.Client(client_id=f"test-{gebruiker}-{time.monotonic_ns()}")
    if gebruiker is not None:
        c.username_pw_set(gebruiker, ww)
    c.on_connect = lambda cl, u, f, rc: resultaat.setdefault("rc", rc)
    c.connect("127.0.0.1", poort, 30)
    c.loop_start()
    for _ in range(50):
        if "rc" in resultaat:
            break
        time.sleep(0.05)
    return c, resultaat.get("rc")


def stop(c):
    c.loop_stop()
    c.disconnect()


@pytest.mark.parametrize("gebruiker, ww", [(None, None), ("backend", "fout"), ("onbekend", "ww-backend-123"),
                                            ("backend", "")])
def test_login_geweigerd(poort, gebruiker, ww):
    c, rc = verbind(poort, gebruiker, ww)
    stop(c)
    assert rc == 4    # foute gebruikersnaam of wachtwoord


def test_juiste_login(poort):
    c, rc = verbind(poort, "backend", "ww-backend-123")
    stop(c)
    assert rc == 0


def test_weegschaal_kan_niet_voor_andere_bak_sturen(poort):
    ontvangen = []
    backend, _ = verbind(poort, "backend", "ww-backend-123")
    backend.on_message = lambda c, u, m: ontvangen.append(m.topic)
    backend.subscribe("gramiq/weegschaal/+")
    time.sleep(0.3)
    w01, rc = verbind(poort, "weegschaal-01", "ww-w01-123")
    assert rc == 0
    w01.publish("gramiq/weegschaal/01", b'{"x":1}')
    w01.publish("gramiq/weegschaal/02", b'{"x":2}')    # niet zijn eigen bak -> genegeerd
    time.sleep(0.5)
    stop(w01)
    stop(backend)
    assert ontvangen == ["gramiq/weegschaal/01"]


def test_weegschaal_mag_niet_meeluisteren(poort):
    toegekend = {}
    w01, _ = verbind(poort, "weegschaal-01", "ww-w01-123")
    w01.on_subscribe = lambda c, u, mid, qos: toegekend.setdefault("qos", qos)
    w01.subscribe("gramiq/#")
    time.sleep(0.4)
    stop(w01)
    assert toegekend["qos"][0] == 0x80


def test_te_groot_pakket_sluit_verbinding(poort):
    s = socket.create_connection(("127.0.0.1", poort), timeout=2)
    # CONNECT-kop met een opgegeven lengte van ~2 MB
    s.sendall(bytes([0x10, 0xFF, 0xFF, 0xFF, 0x00]))
    s.settimeout(2)
    try:
        data = s.recv(10)
    except (ConnectionResetError, socket.timeout):
        data = b""
    s.close()
    assert data == b""     # geen CONNACK, verbinding dicht


@pytest.mark.parametrize("gebruiker, topic, mag", [
    ("simulator", "gramiq/weegschaal/07", True),
    ("simulator", "gramiq/anders", False),
    ("weegschaal-07", "gramiq/weegschaal/07", True),
    ("weegschaal-07", "gramiq/weegschaal/08", False),
    ("weegschaal-07", "gramiq/weegschaal/07/extra", False),
    ("backend", "gramiq/weegschaal/01", False),
    (None, "gramiq/weegschaal/01", False),
])
def test_acl_regels(gebruiker, topic, mag):
    assert mag_publiceren(gebruiker, topic, anoniem=False) is mag


def test_acl_abonneren():
    assert mag_abonneren("backend", "gramiq/weegschaal/+", anoniem=False)
    assert not mag_abonneren("backend", "#", anoniem=False)
    assert not mag_abonneren("simulator", "gramiq/weegschaal/+", anoniem=False)
