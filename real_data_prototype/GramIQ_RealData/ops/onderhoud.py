"""
Onderhoud van een GramIQ-installatie. Bedoeld om automatisch te laten lopen
(Windows Taakplanner of cron, zie productie/SUPPORT_ONDERHOUD.md); kan terwijl de backend draait.

    python ops/onderhoud.py backup  [--map D:/gramiq-backups] [--bewaar 14]
        consistente kopie van de database (online backup), gecontroleerd op beschadiging;
        enkel de laatste 14 kopieën blijven staan. Dagelijks om 23:00.

    python ops/onderhoud.py opruimen [--dagen 400]
        bewaartermijn toepassen (AVG: niet langer bewaren dan nodig). Wekelijks.

    python ops/onderhoud.py controle
        integriteit van de database. Geeft exitcode 1 bij een probleem (voor monitoring).

    python ops/onderhoud.py rapport [--dagen 7]
        AI-Ops weekrapport: fout van de voorspellingen, volstond de bestelling, geweigerde berichten.
        Maandagochtend, naar de beheerder (zie AIOPS.md).

    python ops/onderhoud.py herstel <backupbestand>
        een back-up terugzetten (backend eerst stoppen!). De huidige database wordt eerst
        bewaard als gramiq.db.voor-herstel.

Database: GRAMIQ_DB of data/gramiq.db.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "backend"))
from database import Database, standaard_pad  # noqa: E402

AI = os.path.join(HIER, "..", "ai")


def backup(db: Database, map_: str, bewaar: int) -> int:
    doel = os.path.join(map_, f"gramiq-{time.strftime('%Y%m%d-%H%M%S')}.db")
    db.backup(doel)
    print(f"Back-up gemaakt en gecontroleerd: {doel} ({os.path.getsize(doel) / 1e6:.1f} MB)")
    kopieen = sorted(glob.glob(os.path.join(map_, "gramiq-*.db")))
    for oud in kopieen[:-bewaar] if bewaar > 0 else []:
        os.remove(oud)
        print(f"  oude back-up verwijderd: {os.path.basename(oud)}")
    return 0


def herstel(bestand: str) -> int:
    import sqlite3
    con = sqlite3.connect(bestand)
    ok = con.execute("PRAGMA integrity_check").fetchone()[0]
    con.close()
    if ok != "ok":
        print(f"Back-up is beschadigd ({ok}); niets teruggezet.")
        return 1
    pad = standaard_pad()
    if os.path.exists(pad):
        shutil.copy2(pad, pad + ".voor-herstel")
    for s in ("-wal", "-shm"):
        if os.path.exists(pad + s):
            os.remove(pad + s)
    shutil.copy2(bestand, pad)
    print(f"Teruggezet: {bestand} -> {pad} (vorige versie: {pad}.voor-herstel). Start de backend opnieuw.")
    return 0


def rapport(db: Database, dagen: int) -> int:
    with open(os.path.join(AI, "model_rapport.json")) as f:
        ref = json.load(f)["Test (jan-jun 2023)"]
    with open(os.path.join(AI, "bestel_rapport.json")) as f:
        ref_b = json.load(f)["test (jan-jun 2023)"]["alle_producten"]
    leeg = db.ai_evaluatie_samenvatting(dagen)
    best = db.bestel_evaluatie_samenvatting(dagen)
    with db.verbinding() as con:
        geweigerd = con.execute(
            "SELECT reden, SUM(aantal) FROM geweigerde_berichten "
            "WHERE minuut >= strftime('%Y-%m-%d %H:%M', 'now', 'localtime', ?) GROUP BY reden ORDER BY 2 DESC",
            (f"-{dagen} days",)).fetchall()
    print(f"GramIQ AI-Ops rapport, laatste {dagen} dagen\n")
    print("Wanneer is de bak leeg?")
    if leeg["n"]:
        print(f"  {leeg['n']} voorspellingen getoetst aan {leeg['leeg_momenten']} keer echt leeg")
        print(f"  gemiddelde fout AI       {leeg['mae_model_min']:6.1f} min   (test: {ref['MAE_model_bak_laag']:.1f})")
        print(f"  gemiddelde fout regel    {leeg['mae_baseline_min']:6.1f} min   (test: {ref['MAE_baseline_bak_laag']:.1f})")
        print(f"  echt moment binnen marge {100 * leeg['dekking_marge']:6.1f} %     (test: {100 * ref['dekking_marge']:.1f})")
    else:
        print("  nog geen bak echt leeg geraakt (goed nieuws voor de winkel, maar nog geen meting)")
    print("\nHoeveel bestellen?")
    if best["dagen"]:
        print(f"  {best['dagen']} dagen, bestelling volstond op {100 * best['volstond']:.0f}% "
              f"(test: {100 * ref_b['genoeg_met_bestelling']:.0f}%), fout {best['mae_kg']:.1f} kg "
              f"(test: {ref_b['MAE_model_kg']:.1f})")
    else:
        print("  nog geen dagen geëvalueerd")
    print("\nGeweigerde berichten:", ", ".join(f"{r}: {n}" for r, n in geweigerd) or "geen")
    slecht = (leeg["n"] >= 30 and leeg["mae_model_min"] > 1.5 * ref["MAE_model_bak_laag"]) or \
             (best["dagen"] >= 7 and best["volstond"] < 0.6)
    print("\nOordeel:", "ALARM: plan hertrainen (zie AIOPS.md)" if slecht else "binnen de normen")
    return 1 if slecht else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Onderhoud van de GramIQ-database")
    sub = ap.add_subparsers(dest="actie", required=True)
    b = sub.add_parser("backup")
    b.add_argument("--map", default=os.environ.get("GRAMIQ_BACKUP_MAP", os.path.join(HIER, "..", "data", "backups")))
    b.add_argument("--bewaar", type=int, default=14)
    o = sub.add_parser("opruimen")
    o.add_argument("--dagen", type=int, default=int(os.environ.get("GRAMIQ_BEWAAR_DAGEN", 400)))
    sub.add_parser("controle")
    r = sub.add_parser("rapport")
    r.add_argument("--dagen", type=int, default=7)
    h = sub.add_parser("herstel")
    h.add_argument("bestand")
    a = ap.parse_args(argv)

    if a.actie == "herstel":
        return herstel(a.bestand)
    db = Database()
    try:
        if a.actie == "backup":
            return backup(db, a.map, a.bewaar)
        if a.actie == "opruimen":
            print("Verwijderd:", db.opruimen(a.dagen))
            return 0
        if a.actie == "controle":
            ok = db.integriteit()
            print("Database:", ok)
            return 0 if ok == "ok" else 1
        return rapport(db, a.dagen)
    finally:
        db.sluit()


if __name__ == "__main__":
    sys.exit(main())
