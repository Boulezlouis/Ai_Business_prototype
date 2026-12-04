"""
Gedeelde opzet voor de tests: de backend wordt één keer geladen, zonder MQTT,
met een lege database in een tijdelijke map (de echte data/gramiq.db blijft onaangeroerd).

    cd real_data_prototype/GramIQ_RealData
    python -m pytest                      # alles behalve de trage performantietests
    python -m pytest -m performance       # enkel performantie
    python -m pytest -m "not traag"       # snelle set (CI bij elke commit)
"""
from __future__ import annotations

import os
import sys
import tempfile
from dataclasses import replace

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HIER)
_TMP = tempfile.mkdtemp(prefix="gramiq-test-")
os.environ.update({
    "GRAMIQ_GEEN_MQTT": "1",
    "GRAMIQ_DB": os.path.join(_TMP, "test.db"),
    "GRAMIQ_LOG_MAP": os.path.join(_TMP, "logs"),
    "GRAMIQ_MODUS": "demo",
    "GRAMIQ_LOG_NIVEAU": "WARNING",
})
for pad in (os.path.join(APP, "backend"), os.path.join(APP, "ai"), os.path.join(APP, "ops"), HIER, APP):
    if pad not in sys.path:
        sys.path.insert(0, pad)


def pytest_addoption(parser):
    parser.addoption("--nieuwe-snapshot", action="store_true",
                     help="regressie: schrijf een nieuwe momentopname van de AI-uitvoer (na een bewuste wijziging)")


@pytest.fixture(scope="session")
def main():
    import main as m
    return m


@pytest.fixture(scope="session")
def client(main):
    from fastapi.testclient import TestClient
    return TestClient(main.app)


@pytest.fixture
def inst(main):
    """De instellingen van de draaiende backend; na de test worden ze teruggezet."""
    oud = replace(main.INST)
    yield main.INST
    for veld in oud.__dataclass_fields__:
        setattr(main.INST, veld, getattr(oud, veld))
