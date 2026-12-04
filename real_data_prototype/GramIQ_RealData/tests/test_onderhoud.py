"""Back-up, herstel en bewaartermijn (ops/onderhoud.py en database.py)."""
import os
import sqlite3
import tempfile

import pytest

from database import Database


@pytest.fixture
def db():
    d = Database(os.path.join(tempfile.mkdtemp(), "onderhoud.db"), flush_interval=0.05)
    d.vul_standaard({"01": {"naam": "Broccoli", "stuk_gewicht": 400, "capaciteit": 15000}}, {"01": 0})
    yield d
    d.sluit()


def meting(db, ts, g=1000.0):
    db.bewaar_meting("01", 1, ts, g, g, 10.0, 2)


def test_backup_is_consistent_en_volledig(db, tmp_path):
    for i in range(500):
        meting(db, f"2023-06-01 10:{i // 60:02d}:{i % 60:02d}")
    db.wacht_tot_geschreven()
    doel = db.backup(str(tmp_path / "kopie.db"))
    con = sqlite3.connect(doel)
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert con.execute("SELECT COUNT(*) FROM metingen").fetchone()[0] == 500
    con.close()


def test_backup_rotatie(db, tmp_path):
    import onderhoud
    for i in range(4):
        open(tmp_path / f"gramiq-2023010{i}-000000.db", "w").close()
    onderhoud.backup(db, str(tmp_path), bewaar=3)
    kopieen = sorted(p.name for p in tmp_path.glob("gramiq-*.db"))
    assert len(kopieen) == 3 and "gramiq-20230100-000000.db" not in kopieen


def test_bewaartermijn(db):
    meting(db, "2022-01-01 10:00:00")
    meting(db, "2023-05-01 10:00:00")
    meting(db, "2023-06-01 10:00:00")
    db.wacht_tot_geschreven()
    uit = db.opruimen(bewaar_dagen=60)
    assert uit["metingen"] == 1
    with db.verbinding() as con:
        assert [r[0] for r in con.execute("SELECT tijdstip FROM metingen ORDER BY 1")] == \
            ["2023-05-01 10:00:00", "2023-06-01 10:00:00"]


def test_geweigerde_berichten_vullen_de_schijf_niet(db):
    for _ in range(5000):
        db.bewaar_geweigerd("gewicht_geen_getal", "gramiq/weegschaal/01")
    for i in range(100):
        db.bewaar_geweigerd("topic_ongeldig", f"aanval/{i}/" + "x" * 500)
    db.wacht_tot_geschreven()
    with db.verbinding() as con:
        rijen = con.execute("SELECT reden, topic, SUM(aantal) FROM geweigerde_berichten GROUP BY 1, 2").fetchall()
    assert len(rijen) <= 4      # hoogstens enkele rijen per minuut, geen 5100
    assert {r[1] for r in rijen} == {"gramiq/weegschaal/01", "(ander topic)"}
    assert sum(r[2] for r in rijen) == 5100
