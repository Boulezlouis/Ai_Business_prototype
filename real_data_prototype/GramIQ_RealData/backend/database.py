"""
GramIQ database (SQLite).

Eén bestand (standaard data/gramiq.db) met deze tabellen:

    producten            wat er in een bak ligt (stukgewicht, capaciteit van een volle bak)
    weegschalen          elke fysieke weegschaal (id = bak_id uit het MQTT-topic),
                         gekoppeld aan één product, met eigen tarra
    metingen             elke ontvangen meting: ruw gewicht + gefilterd gewicht, % vol, stuks
    voorspellingen       één AI-voorspelling per weegschaal per minuut
    ai_evaluaties        AI-Ops: elke 'leeg om'-voorspelling naast het echte moment (aiops.py)
    bestel_evaluaties    AI-Ops: bestelvoorstel van een dag naast de echte verkoop
    geweigerde_berichten audit: aantal MQTT-berichten per minuut die de invoercontrole
                         niet doorstonden (enkel reden + topic, nooit de inhoud)
    bestellingen         bestelling zoals een medewerker ze bevestigde, naast het AI-voorstel
                         (menselijk toezicht, AI Act). Een afwijking krijgt een reden uit een
                         vaste lijst: geen vrije tekst, dus ook geen persoonsgegevens
    wijzigingen          audit: wie-loze log van elke wijziging aan producten en weegschalen
                         (gedeelde filiaallogin, bewust geen gebruikers: zie productie/AI_ACT.md)

Er staan geen persoonsgegevens in: een weegschaal meet groenten, geen mensen.

Waarom SQLite: zit standaard in Python, geen extra server op de winkel-PC,
één bestand dat je kan back-uppen. Met WAL-modus kan de backend tegelijk
schrijven (MQTT-thread) en lezen (API).

Schrijven gebeurt in een aparte thread die metingen bundelt (max. ~1 s
vertraging), zodat de MQTT-verwerking nooit op de schijf moet wachten.
"""
from __future__ import annotations

import os
import queue
import re
import sqlite3
import threading
import time
from contextlib import contextmanager

SCHEMA_VERSIE = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS producten (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    naam               TEXT    NOT NULL UNIQUE,
    stuk_gewicht_gram  REAL    NOT NULL CHECK (stuk_gewicht_gram > 0),
    stuk_sd_gram       REAL    NOT NULL DEFAULT 0,
    capaciteit_gram    REAL    NOT NULL CHECK (capaciteit_gram > 0),
    per_tros           INTEGER NOT NULL DEFAULT 0,
    ai_code            INTEGER,         -- productcode in het AI-model (NULL = niet getraind)
    kassa_code         INTEGER          -- artikelcode in de kassa-export (bestelmodel); NULL = geen
);

CREATE TABLE IF NOT EXISTS weegschalen (
    id             TEXT    PRIMARY KEY,          -- bv. '07' (laatste deel van het MQTT-topic)
    naam           TEXT,
    product_id     INTEGER REFERENCES producten(id) ON DELETE SET NULL,
    tarra_gram     REAL    NOT NULL DEFAULT 0,   -- wordt van het ontvangen gewicht afgetrokken
    actief         INTEGER NOT NULL DEFAULT 1,
    aangemaakt_op  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    laatst_gezien  TEXT                          -- tijdstip van de laatste meting
);

CREATE TABLE IF NOT EXISTS metingen (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    weegschaal_id           TEXT    NOT NULL REFERENCES weegschalen(id) ON DELETE CASCADE,
    product_id              INTEGER REFERENCES producten(id) ON DELETE SET NULL,
    tijdstip                TEXT    NOT NULL,    -- 'YYYY-MM-DD HH:MM:SS' volgens de weegschaal
    gewicht_ruw_gram        REAL    NOT NULL,    -- zoals ontvangen
    gewicht_gefilterd_gram  REAL,                -- na tarra + mediaanfilter
    pct_vol                 REAL,
    stuks                   INTEGER,
    ontvangen_op            TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (weegschaal_id, tijdstip)
);
-- UNIQUE (weegschaal_id, tijdstip) is al een index; de oude dubbele index kost 20% schijfruimte
DROP INDEX IF EXISTS idx_metingen_weegschaal_tijd;

CREATE TABLE IF NOT EXISTS voorspellingen (
    weegschaal_id       TEXT NOT NULL REFERENCES weegschalen(id) ON DELETE CASCADE,
    tijdstip            TEXT NOT NULL,           -- minuut: 'YYYY-MM-DD HH:MM'
    minuten             REAL,                    -- leeg over ... open minuten
    minuten_min         REAL,
    minuten_max         REAL,
    leeg_om             TEXT,
    methode             TEXT,
    verbruik_g_per_min  REAL,
    PRIMARY KEY (weegschaal_id, tijdstip)
);

CREATE TABLE IF NOT EXISTS ai_evaluaties (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    weegschaal_id      TEXT NOT NULL,
    voorspeld_op       TEXT NOT NULL,            -- tijdstip van de voorspelling
    leeg_echt          TEXT NOT NULL,            -- wanneer de bak echt leeg raakte
    pct_vol            REAL,                     -- vulgraad op het moment van voorspellen
    fout_model_min     REAL NOT NULL,
    fout_baseline_min  REAL NOT NULL,
    binnen_marge       INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_eval_tijd ON ai_evaluaties (leeg_echt);

CREATE TABLE IF NOT EXISTS bestel_evaluaties (
    datum          TEXT NOT NULL,
    weegschaal_id  TEXT NOT NULL,
    verwacht_kg    REAL,
    veilig_kg      REAL,
    verkocht_kg    REAL,
    volstond       INTEGER,
    PRIMARY KEY (datum, weegschaal_id)
);

-- per minuut geteld (niet één rij per bericht): een aanvaller die rommel stuurt kan zo
-- de schijf niet vullen
CREATE TABLE IF NOT EXISTS geweigerde_berichten (
    minuut   TEXT NOT NULL,                  -- 'YYYY-MM-DD HH:MM' (klok van de server)
    reden    TEXT NOT NULL,
    topic    TEXT NOT NULL,
    aantal   INTEGER NOT NULL,
    PRIMARY KEY (minuut, reden, topic)
);

-- menselijk toezicht: de AI stelt voor, een medewerker beslist (één rij per bak per dag)
CREATE TABLE IF NOT EXISTS bestellingen (
    datum          TEXT NOT NULL,                 -- 'YYYY-MM-DD'
    weegschaal_id  TEXT NOT NULL,
    product_id     INTEGER REFERENCES producten(id) ON DELETE SET NULL,
    voorstel_kg    REAL NOT NULL,                 -- wat de AI voorstelde
    besteld_kg     REAL NOT NULL CHECK (besteld_kg >= 0),
    reden          TEXT,                          -- code uit main.REDENEN, verplicht bij afwijking
    bevestigd_op   TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (datum, weegschaal_id)
);

CREATE TABLE IF NOT EXISTS wijzigingen (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    tijdstip  TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    actie     TEXT NOT NULL,
    details   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schema_info (
    sleutel TEXT PRIMARY KEY,
    waarde  TEXT
);
"""


def standaard_pad() -> str:
    hier = os.path.dirname(os.path.abspath(__file__))
    return os.environ.get("GRAMIQ_DB", os.path.join(hier, "..", "data", "gramiq.db"))


class Database:
    def __init__(self, pad: str | None = None, flush_interval: float = 1.0):
        self.pad = os.path.abspath(pad or standaard_pad())
        os.makedirs(os.path.dirname(self.pad), exist_ok=True)
        self.flush_interval = flush_interval
        self._wachtrij: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        with self.verbinding() as con:
            con.executescript(SCHEMA)
            self._migreer(con)
            con.execute("INSERT OR REPLACE INTO schema_info VALUES ('versie', ?)", (str(SCHEMA_VERSIE),))
        self._schrijver = threading.Thread(target=self._schrijf_lus, name="db-schrijver", daemon=True)
        self._schrijver.start()

    @staticmethod
    def _migreer(con: sqlite3.Connection):
        """Oudere databases bijwerken (CREATE TABLE IF NOT EXISTS voegt geen kolommen toe)."""
        kolommen = {r[1] for r in con.execute("PRAGMA table_info(producten)")}
        if "kassa_code" not in kolommen:
            con.execute("ALTER TABLE producten ADD COLUMN kassa_code INTEGER")

    # ------------------------------------------------------------ verbinding
    def _open(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.pad, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode = WAL")
        con.execute("PRAGMA synchronous = NORMAL")
        con.execute("PRAGMA foreign_keys = ON")
        return con

    @contextmanager
    def verbinding(self):
        """Korte verbinding voor lezen of een losse schrijfactie (commit bij succes)."""
        con = self._open()
        try:
            yield con
            con.commit()
        finally:
            con.close()

    # -------------------------------------------------------- startgegevens
    def vul_standaard(self, producten: dict, product_codes: dict):
        """Eerste start: producten en weegschalen uit de oude vaste configuratie overnemen.

        `producten` = weegschaal_model.PRODUCTEN ({bak_id: {...}}). Gebeurt enkel
        als de tabel producten nog leeg is; daarna is de database de bron.
        """
        with self.verbinding() as con:
            if con.execute("SELECT COUNT(*) FROM producten").fetchone()[0]:
                return False
            for bak_id, p in producten.items():
                cur = con.execute(
                    "INSERT INTO producten (naam, stuk_gewicht_gram, stuk_sd_gram, capaciteit_gram, per_tros, ai_code, "
                    "kassa_code) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (p["naam"], p["stuk_gewicht"], p.get("stuk_sd", 0), p["capaciteit"],
                     int(bool(p.get("tros"))), product_codes.get(bak_id), p.get("item_code")),
                )
                con.execute(
                    "INSERT OR IGNORE INTO weegschalen (id, naam, product_id) VALUES (?, ?, ?)",
                    (bak_id, f"Bak {bak_id}", cur.lastrowid),
                )
            return True

    def vul_kassa_codes(self, producten: dict):
        """Database van vóór schema 3: de kassacode van de standaardproducten invullen."""
        with self.verbinding() as con:
            for p in producten.values():
                con.execute("UPDATE producten SET kassa_code = ? WHERE naam = ? AND kassa_code IS NULL",
                            (p.get("item_code"), p["naam"]))

    # ---------------------------------------------------------- configuratie
    def weegschaal_config(self) -> dict:
        """{weegschaal_id: {product + tarra}} voor alle actieve weegschalen."""
        with self.verbinding() as con:
            rijen = con.execute(
                """SELECT w.id AS weegschaal_id, w.naam AS weegschaal_naam, w.tarra_gram, w.actief,
                          p.id AS product_id, p.naam, p.stuk_gewicht_gram, p.stuk_sd_gram,
                          p.capaciteit_gram, p.per_tros, p.ai_code, p.kassa_code
                   FROM weegschalen w LEFT JOIN producten p ON p.id = w.product_id"""
            ).fetchall()
        return {r["weegschaal_id"]: dict(r) for r in rijen}

    def registreer_onbekende_weegschaal(self, weegschaal_id: str, tijdstip: str):
        """Een nieuwe weegschaal die zich meldt, komt in de lijst (nog zonder product)."""
        with self.verbinding() as con:
            con.execute(
                "INSERT OR IGNORE INTO weegschalen (id, naam, laatst_gezien) VALUES (?, ?, ?)",
                (weegschaal_id, f"Bak {weegschaal_id}", tijdstip),
            )

    def producten(self) -> list[dict]:
        with self.verbinding() as con:
            return [dict(r) for r in con.execute("SELECT * FROM producten ORDER BY id")]

    def weegschalen(self) -> list[dict]:
        with self.verbinding() as con:
            return [dict(r) for r in con.execute(
                """SELECT w.*, p.naam AS product_naam,
                          (SELECT COUNT(*) FROM metingen m WHERE m.weegschaal_id = w.id) AS aantal_metingen
                   FROM weegschalen w LEFT JOIN producten p ON p.id = w.product_id
                   ORDER BY w.id""")]

    # -------------------------------------------------------------- schrijven
    # ------------------------------------------------------------- beheer
    def product(self, product_id: int) -> dict | None:
        with self.verbinding() as con:
            r = con.execute("SELECT * FROM producten WHERE id = ?", (product_id,)).fetchone()
        return dict(r) if r else None

    def product_toevoegen(self, naam: str, stuk_gewicht: float, stuk_sd: float, capaciteit: float,
                          per_tros: bool, kassa_code: int | None, ai_code: int | None) -> dict:
        """Nieuw product; sqlite3.IntegrityError als de naam al bestaat."""
        with self.verbinding() as con:
            cur = con.execute(
                "INSERT INTO producten (naam, stuk_gewicht_gram, stuk_sd_gram, capaciteit_gram, per_tros, ai_code, "
                "kassa_code) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (naam, stuk_gewicht, stuk_sd, capaciteit, int(per_tros), ai_code, kassa_code))
            nieuw_id = cur.lastrowid
        return self.product(nieuw_id)

    def weegschaal_bijwerken(self, weegschaal_id: str, velden: dict) -> dict | None:
        """Werk naam, product_id, tarra_gram en/of actief bij. None als de weegschaal niet bestaat."""
        toegelaten = {"naam", "product_id", "tarra_gram", "actief"}
        velden = {k: v for k, v in velden.items() if k in toegelaten}
        with self.verbinding() as con:
            if con.execute("SELECT 1 FROM weegschalen WHERE id = ?", (weegschaal_id,)).fetchone() is None:
                return None
            for k, v in velden.items():   # kolomnamen komen uit de vaste lijst hierboven, nooit uit invoer
                con.execute(f"UPDATE weegschalen SET {k} = ? WHERE id = ?", (v, weegschaal_id))  # nosec B608
            r = con.execute(
                """SELECT w.*, p.naam AS product_naam FROM weegschalen w
                   LEFT JOIN producten p ON p.id = w.product_id WHERE w.id = ?""", (weegschaal_id,)).fetchone()
        return dict(r)

    def bevestig_bestelling(self, datum: str, weegschaal_id: str, product_id: int | None, voorstel_kg: float,
                            besteld_kg: float, reden: str | None) -> dict:
        """Opslaan (of op dezelfde dag overschrijven) wat de medewerker bestelt."""
        with self.verbinding() as con:
            con.execute(
                """INSERT INTO bestellingen (datum, weegschaal_id, product_id, voorstel_kg, besteld_kg, reden)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (datum, weegschaal_id) DO UPDATE SET
                     product_id = excluded.product_id, voorstel_kg = excluded.voorstel_kg,
                     besteld_kg = excluded.besteld_kg, reden = excluded.reden,
                     bevestigd_op = datetime('now', 'localtime')""",
                (datum, weegschaal_id, product_id, voorstel_kg, besteld_kg, reden))
            r = con.execute("SELECT * FROM bestellingen WHERE datum = ? AND weegschaal_id = ?",
                            (datum, weegschaal_id)).fetchone()
        return dict(r)

    def bestellingen_van(self, datum: str) -> dict:
        with self.verbinding() as con:
            return {r["weegschaal_id"]: dict(r) for r in
                    con.execute("SELECT * FROM bestellingen WHERE datum = ?", (datum,))}

    def bestelling_samenvatting(self, dagen: int) -> dict:
        """AI-Ops: hoe vaak volgen de medewerkers het voorstel, en waarom niet?

        Aangepast = meer dan 0,5 kg en meer dan 10% naast het voorstel (zelfde grens als main.afwijking_groot)."""
        with self.verbinding() as con:
            laatste = con.execute("SELECT MAX(datum) FROM bestellingen").fetchone()[0]
            if laatste is None:
                return {"bevestigd": 0, "aangepast": 0, "aangepast_pct": None,
                        "gem_afwijking_kg": None, "redenen": {}}
            van = _dagen_terug(laatste + " 00:00:00", dagen)[:10]
            r = con.execute(
                """SELECT COUNT(*) n, SUM(ABS(besteld_kg - voorstel_kg) > MAX(0.5, 0.1 * voorstel_kg)) aangepast, AVG(besteld_kg - voorstel_kg) afw
                   FROM bestellingen WHERE datum > ?""", (van,)).fetchone()
            redenen = {rd: n for rd, n in con.execute(
                """SELECT reden, COUNT(*) FROM bestellingen WHERE datum > ? AND reden IS NOT NULL
                   GROUP BY reden ORDER BY 2 DESC""", (van,))}
        return {"bevestigd": r["n"], "aangepast": r["aangepast"] or 0,
                "aangepast_pct": round((r["aangepast"] or 0) / r["n"], 3) if r["n"] else None,
                "gem_afwijking_kg": round(r["afw"], 2) if r["afw"] is not None else None,
                "redenen": redenen, "van": van, "tot": laatste}

    def log_wijziging(self, actie: str, details: str):
        with self.verbinding() as con:
            con.execute("INSERT INTO wijzigingen (actie, details) VALUES (?, ?)", (actie, details[:1000]))

    def wijzigingen(self, limiet: int = 50) -> list[dict]:
        with self.verbinding() as con:
            return [dict(r) for r in con.execute(
                "SELECT * FROM wijzigingen ORDER BY id DESC LIMIT ?", (limiet,))]

    def bewaar_meting(self, weegschaal_id, product_id, tijdstip, ruw, gefilterd, pct_vol, stuks):
        self._wachtrij.put(("meting", (weegschaal_id, product_id, tijdstip, ruw, gefilterd, pct_vol, stuks)))

    def bewaar_voorspelling(self, weegschaal_id, minuut, v: dict):
        self._wachtrij.put(("voorspelling", (
            weegschaal_id, minuut, v["minuten"], v["minuten_min"], v["minuten_max"],
            v.get("leeg_om"), v.get("methode"), v.get("verbruik_g_per_min"),
        )))

    def bewaar_ai_evaluaties(self, rijen: list[tuple]):
        self._wachtrij.put(("ai_eval", rijen))

    def bewaar_bestel_evaluatie(self, rij: tuple):
        self._wachtrij.put(("bestel_eval", rij))

    def bewaar_geweigerd(self, reden: str, topic: str):
        if not re.match(r"^gramiq/weegschaal/\d{1,3}$", topic):
            topic = "(ander topic)"     # geen willekeurige tekst van buitenaf in de database
        self._wachtrij.put(("geweigerd", (time.strftime("%Y-%m-%d %H:%M"), reden[:40], topic)))

    def _schrijf_lus(self):
        con = self._open()
        try:
            while not self._stop.is_set() or not self._wachtrij.empty():
                try:
                    eerste = self._wachtrij.get(timeout=self.flush_interval)
                except queue.Empty:
                    continue
                items = [eerste]
                deadline = time.monotonic() + self.flush_interval
                while len(items) < 5000 and time.monotonic() < deadline:
                    try:
                        items.append(self._wachtrij.get(timeout=max(0.0, deadline - time.monotonic())))
                    except queue.Empty:
                        break
                self._schrijf(con, items)
                for _ in items:
                    self._wachtrij.task_done()
        finally:
            con.close()

    @staticmethod
    def _schrijf(con, items):
        metingen = [d for (soort, d) in items if soort == "meting"]
        voorsp = [d for (soort, d) in items if soort == "voorspelling"]
        ai_eval = [r for (soort, d) in items if soort == "ai_eval" for r in d]
        bestel = [d for (soort, d) in items if soort == "bestel_eval"]
        geweigerd = [d for (soort, d) in items if soort == "geweigerd"]
        try:
            if metingen:
                con.executemany(
                    """INSERT INTO metingen (weegschaal_id, product_id, tijdstip, gewicht_ruw_gram,
                                             gewicht_gefilterd_gram, pct_vol, stuks)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT (weegschaal_id, tijdstip) DO UPDATE SET
                           product_id = excluded.product_id,
                           gewicht_ruw_gram = excluded.gewicht_ruw_gram,
                           gewicht_gefilterd_gram = excluded.gewicht_gefilterd_gram,
                           pct_vol = excluded.pct_vol,
                           stuks = excluded.stuks,
                           ontvangen_op = datetime('now', 'localtime')""",
                    metingen,
                )
                laatst = {}
                for d in metingen:
                    laatst[d[0]] = max(laatst.get(d[0], ""), d[2])
                con.executemany(
                    "UPDATE weegschalen SET laatst_gezien = ? WHERE id = ?",
                    [(ts, ws) for ws, ts in laatst.items()],
                )
            if voorsp:
                con.executemany(
                    "INSERT OR REPLACE INTO voorspellingen VALUES (?, ?, ?, ?, ?, ?, ?, ?)", voorsp)
            if ai_eval:
                con.executemany(
                    """INSERT INTO ai_evaluaties (weegschaal_id, voorspeld_op, leeg_echt, pct_vol,
                                                  fout_model_min, fout_baseline_min, binnen_marge)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""", ai_eval)
            if bestel:
                con.executemany("INSERT OR REPLACE INTO bestel_evaluaties VALUES (?, ?, ?, ?, ?, ?)", bestel)
            if geweigerd:
                con.executemany(
                    """INSERT INTO geweigerde_berichten VALUES (?, ?, ?, 1)
                       ON CONFLICT (minuut, reden, topic) DO UPDATE SET aantal = aantal + 1""", geweigerd)
            con.commit()
        except sqlite3.Error as e:
            con.rollback()
            print(f"!! Databasefout, {len(items)} records niet bewaard: {e}")

    def wacht_tot_geschreven(self, timeout: float = 10.0) -> bool:
        """Blokkeert tot alles in de wachtrij op schijf staat (handig bij afsluiten en in tests)."""
        einde = time.monotonic() + timeout
        while self._wachtrij.unfinished_tasks:
            if time.monotonic() > einde:
                return False
            time.sleep(0.02)
        return True

    def sluit(self):
        self._stop.set()
        self._schrijver.join(timeout=10)

    # ---------------------------------------------------------------- lezen
    def laatste_dag_metingen(self, weegschaal_id: str) -> list[sqlite3.Row]:
        """Alle metingen van de dag van de laatste meting (om de filter/verbruik te herstellen)."""
        with self.verbinding() as con:
            laatste = con.execute(
                "SELECT MAX(tijdstip) FROM metingen WHERE weegschaal_id = ?", (weegschaal_id,)
            ).fetchone()[0]
            if laatste is None:
                return []
            return con.execute(
                """SELECT tijdstip, gewicht_ruw_gram FROM metingen
                   WHERE weegschaal_id = ? AND tijdstip >= ? AND tijdstip <= ?
                   ORDER BY tijdstip""",
                (weegschaal_id, laatste[:10] + " 00:00:00", laatste),
            ).fetchall()

    def laatste_voorspelling(self, weegschaal_id: str):
        with self.verbinding() as con:
            r = con.execute(
                "SELECT * FROM voorspellingen WHERE weegschaal_id = ? ORDER BY tijdstip DESC LIMIT 1",
                (weegschaal_id,),
            ).fetchone()
        return dict(r) if r else None

    def historiek_per_minuut(self, weegschaal_id: str, van: str, tot: str) -> list[dict]:
        """Laatste gefilterde gewicht per minuut + de voorspelling van die minuut."""
        with self.verbinding() as con:
            rijen = con.execute(
                """WITH per_minuut AS (
                       SELECT substr(tijdstip, 1, 16) AS minuut, MAX(tijdstip) AS laatste
                       FROM metingen
                       WHERE weegschaal_id = ? AND tijdstip BETWEEN ? AND ?
                       GROUP BY minuut)
                   SELECT pm.minuut, m.gewicht_gefilterd_gram AS gewicht, v.minuten AS voorspelling_min
                   FROM per_minuut pm
                   JOIN metingen m ON m.weegschaal_id = ? AND m.tijdstip = pm.laatste
                   LEFT JOIN voorspellingen v ON v.weegschaal_id = ? AND v.tijdstip = pm.minuut
                   ORDER BY pm.minuut""",
                (weegschaal_id, van, tot, weegschaal_id, weegschaal_id),
            ).fetchall()
        return [{"tijd": r["minuut"][11:16], "gewicht": round(r["gewicht"]) if r["gewicht"] is not None else None,
                 "voorspelling_min": r["voorspelling_min"]} for r in rijen]

    def metingen(self, weegschaal_id: str, van: str | None, tot: str | None, limiet: int) -> list[dict]:
        sql = "SELECT * FROM metingen WHERE weegschaal_id = ?"
        args: list = [weegschaal_id]
        if van:
            sql += " AND tijdstip >= ?"
            args.append(van)
        if tot:
            sql += " AND tijdstip <= ?"
            args.append(tot)
        sql += " ORDER BY tijdstip DESC LIMIT ?"
        args.append(limiet)
        with self.verbinding() as con:
            return [dict(r) for r in con.execute(sql, args)][::-1]

    def statistiek(self) -> dict:
        with self.verbinding() as con:
            tel = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # nosec B608 - vaste tabelnamen, geen invoer
                   for t in ("producten", "weegschalen", "metingen", "voorspellingen")}
            eerste, laatste = con.execute("SELECT MIN(tijdstip), MAX(tijdstip) FROM metingen").fetchone()
        grootte = sum(os.path.getsize(self.pad + s) for s in ("", "-wal") if os.path.exists(self.pad + s))
        # bewust zonder bestandspad: dat bevat de Windows-gebruikersnaam (privacy)
        return {"bestand": os.path.basename(self.pad), "grootte_mb": round(grootte / 1e6, 2), "aantallen": tel,
                "eerste_meting": eerste, "laatste_meting": laatste,
                "wachtrij": self._wachtrij.qsize()}

    # ---------------------------------------------------------------- AI-Ops
    def ai_evaluatie_samenvatting(self, dagen: int) -> dict:
        """Fout van de 'leeg om'-voorspellingen over de laatste `dagen` (in de tijd van de data)."""
        with self.verbinding() as con:
            laatste = con.execute("SELECT MAX(leeg_echt) FROM ai_evaluaties").fetchone()[0]
            if laatste is None:
                return {"n": 0, "leeg_momenten": 0, "mae_model_min": None, "mae_baseline_min": None,
                        "dekking_marge": None, "per_bak": {}}
            van = _dagen_terug(laatste, dagen)
            r = con.execute(
                """SELECT COUNT(*) n, COUNT(DISTINCT weegschaal_id || leeg_echt) momenten,
                          AVG(fout_model_min) mae, AVG(fout_baseline_min) base, AVG(binnen_marge) dekking
                   FROM ai_evaluaties WHERE leeg_echt >= ?""", (van,)).fetchone()
            per_bak = {b: {"n": n, "mae_model_min": round(m, 1), "mae_baseline_min": round(bl, 1)}
                       for b, n, m, bl in con.execute(
                           """SELECT weegschaal_id, COUNT(*), AVG(fout_model_min), AVG(fout_baseline_min)
                              FROM ai_evaluaties WHERE leeg_echt >= ? GROUP BY weegschaal_id ORDER BY 1""", (van,))}
        return {"n": r["n"], "leeg_momenten": r["momenten"], "van": van, "tot": laatste,
                "mae_model_min": round(r["mae"], 1), "mae_baseline_min": round(r["base"], 1),
                "dekking_marge": round(r["dekking"], 3), "per_bak": per_bak}

    def bestel_evaluatie_samenvatting(self, dagen: int) -> dict:
        with self.verbinding() as con:
            laatste = con.execute("SELECT MAX(datum) FROM bestel_evaluaties").fetchone()[0]
            if laatste is None:
                return {"dagen": 0, "volstond": None, "mae_kg": None}
            van = _dagen_terug(laatste + " 00:00:00", dagen)[:10]
            r = con.execute(
                """SELECT COUNT(DISTINCT datum) d, COUNT(*) n, AVG(volstond) v, AVG(ABS(verwacht_kg - verkocht_kg)) mae
                   FROM bestel_evaluaties WHERE datum > ?""", (van,)).fetchone()
        return {"dagen": r["d"], "product_dagen": r["n"], "van": van, "tot": laatste,
                "volstond": round(r["v"], 3), "mae_kg": round(r["mae"], 2)}

    # ------------------------------------------------------------ onderhoud
    def opruimen(self, bewaar_dagen: int) -> dict:
        """Bewaartermijn: metingen, voorspellingen en audit ouder dan `bewaar_dagen` verwijderen.

        Gerekend vanaf de laatste meting (zodat ook gesimuleerde data correct opgeruimd wordt).
        AI-evaluaties blijven langer (2x) bewaard: die zijn nodig om trends te zien.
        """
        with self.verbinding() as con:
            laatste = con.execute("SELECT MAX(tijdstip) FROM metingen").fetchone()[0]
            if laatste is None:
                return {"metingen": 0, "voorspellingen": 0, "geweigerde_berichten": 0, "ai_evaluaties": 0}
            grens = _dagen_terug(laatste, bewaar_dagen)
            uit = {
                "metingen": con.execute("DELETE FROM metingen WHERE tijdstip < ?", (grens,)).rowcount,
                "voorspellingen": con.execute("DELETE FROM voorspellingen WHERE tijdstip < ?", (grens[:16],)).rowcount,
                "geweigerde_berichten": con.execute(
                    "DELETE FROM geweigerde_berichten WHERE minuut < strftime('%Y-%m-%d %H:%M', 'now', 'localtime', ?)",
                    (f"-{int(bewaar_dagen)} days",)).rowcount,
                "ai_evaluaties": con.execute("DELETE FROM ai_evaluaties WHERE leeg_echt < ?",
                                             (_dagen_terug(laatste, 2 * bewaar_dagen),)).rowcount,
            }
        with self.verbinding() as con:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return uit

    def backup(self, doel: str) -> str:
        """Consistente kopie terwijl de backend draait (SQLite online backup API)."""
        os.makedirs(os.path.dirname(os.path.abspath(doel)), exist_ok=True)
        bron = self._open()
        try:
            kopie = sqlite3.connect(doel)
            try:
                bron.backup(kopie)
                ok = kopie.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                kopie.close()
        finally:
            bron.close()
        if ok != "ok":
            raise sqlite3.DatabaseError(f"Back-up {doel} is beschadigd: {ok}")
        return doel

    def integriteit_snel(self) -> bool:
        """Snelle controle voor /api/health: kan de database gelezen worden?"""
        with self.verbinding() as con:
            return con.execute("SELECT 1").fetchone()[0] == 1

    def integriteit(self) -> str:
        with self.verbinding() as con:
            return con.execute("PRAGMA integrity_check").fetchone()[0]


def _dagen_terug(tijdstip: str, dagen: int) -> str:
    from datetime import datetime, timedelta
    t = datetime.strptime(tijdstip[:19], "%Y-%m-%d %H:%M:%S")
    return (t - timedelta(days=dagen)).strftime("%Y-%m-%d %H:%M:%S")
