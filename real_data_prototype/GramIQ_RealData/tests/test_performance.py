"""
Performantietests (python -m pytest -m performance).

Eisen (afgeleid uit de SLA, zie productie/SLA.md):
  * verwerking: >= 200 berichten/s op één kern. Eén winkel met 40 weegschalen die elke
    10 s meten = 4 berichten/s, dus 50x reserve.
  * API: p95 < 200 ms voor de routes die het dashboard elke seconde opvraagt.
  * AI-lab: p95 < 500 ms (de zwaarste route, rekent het model live).
  * de database groeit hoogstens 300 MB per weegschaal per jaar (1 meting per 10 s, 14 u per dag);
    met de bewaartermijn van 400 dagen is dat ~12 GB voor 40 weegschalen (zie INFRASTRUCTUUR.md).

Voor een belastingstest tegen een échte draaiende installatie (broker + backend), zie
tests/belastingstest.py.
"""
import json
import statistics
import time

import pytest

import replay

pytestmark = pytest.mark.performance


@pytest.fixture(autouse=True)
def geen_rate_limit(inst):
    inst.rate_limit_per_min = 0     # we meten snelheid, niet de bescherming tegen misbruik


@pytest.fixture(scope="module")
def een_dag():
    return replay.berichten("2023-06-02 08:30", dagen=1)


def p95(waarden):
    return statistics.quantiles(waarden, n=20)[-1]


def test_verwerkingssnelheid(main, een_dag):
    t0 = time.perf_counter()
    for topic, payload in een_dag:
        main.verwerk_bericht(topic, payload)
    duur = time.perf_counter() - t0
    snelheid = len(een_dag) / duur
    print(f"\n{len(een_dag)} berichten in {duur:.1f} s = {snelheid:.0f} berichten/s")
    assert snelheid >= 200


def test_ongeldige_berichten_zijn_goedkoop(main):
    """Een aanvaller die rommel stuurt, mag de backend niet vertragen (validatie vóór verwerking)."""
    rommel = [b"x" * 3000, b"{}", json.dumps({"bak_id": "01", "gewicht_gram": "abc"}).encode()] * 5000
    t0 = time.perf_counter()
    for p in rommel:
        main.verwerk_bericht("gramiq/weegschaal/01", p)
    snelheid = len(rommel) / (time.perf_counter() - t0)
    print(f"\nongeldige berichten: {snelheid:.0f}/s")
    assert snelheid >= 5000


@pytest.mark.parametrize("pad, max_ms", [
    ("/api/bakken", 200), ("/api/status", 200), ("/api/bestelling", 200), ("/api/historiek/01?uren=4", 200),
    ("/api/aiops", 300), ("/api/lab/leeg?bak=02&kg=4&tijd=15:00", 500),
])
def test_api_latentie(client, main, een_dag, pad, max_ms):
    if not main.laatste_metingen:
        for topic, payload in een_dag[:20000]:
            main.verwerk_bericht(topic, payload)
        main.db.wacht_tot_geschreven()
    client.get(pad)   # opwarmen (caches)
    tijden = []
    for _ in range(100):
        t0 = time.perf_counter()
        r = client.get(pad)
        tijden.append((time.perf_counter() - t0) * 1000)
        assert r.status_code == 200
    print(f"\n{pad}: p50 {statistics.median(tijden):.1f} ms, p95 {p95(tijden):.1f} ms")
    assert p95(tijden) < max_ms


def test_databasegroei(main, een_dag):
    if main.db.statistiek()["aantallen"]["metingen"] < len(een_dag) // 2:
        for topic, payload in een_dag:
            main.verwerk_bericht(topic, payload)
    main.db.wacht_tot_geschreven()
    with main.db.verbinding() as con:
        con.isolation_level = None
        con.execute("VACUUM")                             # vrije pagina's niet meetellen
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")   # WAL-bestand mee in de database, anders dubbel geteld
    st = main.db.statistiek()
    per_meting = st["grootte_mb"] * 1e6 / max(st["aantallen"]["metingen"], 1)
    # 1 meting per 10 s, 14 uur per dag (8u-22u), 365 dagen
    per_jaar_mb = per_meting * 6 * 60 * 14 * 365 / 1e6
    print(f"\n{per_meting:.0f} bytes per meting -> ~{per_jaar_mb:.0f} MB per weegschaal per jaar")
    assert per_jaar_mb < 300
