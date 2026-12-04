"""
Speelt echte verkoopdagen af als weegschaalberichten, zonder te wachten en zonder broker.

Zelfde stappen als simulator/simulator.py, maar de berichten gaan rechtstreeks naar een
functie (bv. main.verwerk_bericht). Gebruikt door de AI-Ops-, regressie- en performantietests.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "ai"))
from echte_data import verkopen_per_bak  # noqa: E402
from weegschaal_model import (PRODUCTEN, kassa_naar_klanten, meet, meet_tijdstippen,  # noqa: E402
                              naar_datetime, simuleer_bak)


def berichten(start: str = "2023-06-01 08:30", dagen: float = 1, interval: float = 10.0, seed: int = 7):
    """Lijst van (topic, payload_bytes) in tijdsvolgorde, zoals de simulator ze zou publiceren."""
    rng = np.random.default_rng(seed)
    stream_start = datetime.fromisoformat(start)
    sim_start = stream_start.replace(hour=0, minute=0, second=0, microsecond=0)
    sim_eind = stream_start + timedelta(days=dagen)
    df = verkopen_per_bak(PRODUCTEN, sim_start, sim_eind + timedelta(hours=1))
    stromen = []
    for bak, p in PRODUCTEN.items():
        d = df[df.bak_id == bak]
        klanten = kassa_naar_klanten(d.ts, d.gram, p["stuk_gewicht"], rng)
        sim = simuleer_bak(bak, klanten, sim_start, sim_eind, rng)
        t = meet_tijdstippen(stream_start, sim_eind, interval) + rng.uniform(0, interval)
        tt, gewicht = meet(sim, t, rng)
        stromen.append(pd.DataFrame({"t": tt, "bak_id": bak, "gewicht": gewicht}))
    alle = pd.concat(stromen).sort_values("t").reset_index(drop=True)
    uit = []
    for rij in alle.itertuples(index=False):
        payload = {"bak_id": rij.bak_id, "gewicht_gram": float(rij.gewicht),
                   "timestamp": naar_datetime(rij.t).strftime("%Y-%m-%d %H:%M:%S")}
        uit.append((f"gramiq/weegschaal/{rij.bak_id}", json.dumps(payload).encode()))
    return uit
