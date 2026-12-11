"""
Maakt de demovideo "GramIQ in productie" (mp4, 1920x1080) voor de presentatie.

Start een volledige opstelling zoals in het pilotfiliaal (broker met login, backend met
aanmeldpagina en beheerderscode, simulator op een zaterdag uit de testperiode), en laat
dan een browser (Microsoft Edge) een werkdag doorlopen met ondertitels:
aanmelden -> live bakken -> bestelling bevestigen en aanpassen -> AI-Ops -> nieuwe weegschaal
koppelen (beheer) -> afmelden.

Eenmalig (los van het project, in een eigen omgeving):
    python -m venv opname-venv
    opname-venv\\Scripts\\python -m pip install playwright imageio-ffmpeg "paho-mqtt<2"
Daarna:
    opname-venv\\Scripts\\python presentatie\\maak_demo_video.py
Resultaat: presentatie/GramIQ_in_productie.mp4

De opstelling gebruikt een eigen database en eigen poorten (8020, 1895): een draaiende
demo of de echte data/gramiq.db worden niet aangeraakt.
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

import imageio_ffmpeg
import paho.mqtt.client as mqtt
from playwright.sync_api import sync_playwright

HIER = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HIER)
APP = os.path.join(ROOT, "real_data_prototype", "GramIQ_RealData")
PY = os.path.join(ROOT, ".venv", "Scripts" if os.name == "nt" else "bin", "python" + (".exe" if os.name == "nt" else ""))
UIT = os.path.join(HIER, "GramIQ_in_productie.mp4")

POORT, MQTT_POORT = 8020, 1895
URL = f"http://127.0.0.1:{POORT}"
GEBRUIKER, WACHTWOORD = "winkel", "Groenten-2026!"
BEHEERCODE = "Beheer-GramIQ-77"
START = "2023-06-03 10:30"          # een gewone zaterdag uit de testperiode (nooit gezien tijdens training)
SNELHEID = 60                       # 1 seconde video = 1 minuut in de winkel

TMP = tempfile.mkdtemp(prefix="gramiq-video-")
WW_BACKEND, WW_SIM = secrets.token_urlsafe(12), secrets.token_urlsafe(12)
processen: list[subprocess.Popen] = []


# ------------------------------------------------------------------ opstelling
def start(cmd, cwd, **env):
    log = open(os.path.join(TMP, f"{len(processen)}.log"), "w", encoding="utf-8")
    p = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, "PYTHONIOENCODING": "utf-8", **env},
                         stdout=log, stderr=subprocess.STDOUT)
    processen.append(p)
    return p


def api(pad):
    req = urllib.request.Request(URL + pad, headers={
        "Authorization": "Basic " + base64.b64encode(f"{GEBRUIKER}:{WACHTWOORD}".encode()).decode()})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read())


def opstelling():
    start([PY, "mqtt_broker.py", "--poort", str(MQTT_POORT)], APP,
          MQTT_GEBRUIKERS=f"backend:{WW_BACKEND},simulator:{WW_SIM}")
    start([PY, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(POORT),
           "--log-level", "warning", "--no-server-header"], os.path.join(APP, "backend"),
          GRAMIQ_DB=os.path.join(TMP, "video.db"), GRAMIQ_LOG_MAP=os.path.join(TMP, "logs"),
          GRAMIQ_DASHBOARD_GEBRUIKER=GEBRUIKER, GRAMIQ_DASHBOARD_WACHTWOORD=WACHTWOORD,
          GRAMIQ_BEHEER_WACHTWOORD=BEHEERCODE, GRAMIQ_DOCS="0",
          MQTT_HOST="127.0.0.1", MQTT_POORT=str(MQTT_POORT), MQTT_GEBRUIKER="backend", MQTT_WACHTWOORD=WW_BACKEND)
    for _ in range(240):
        try:
            if api("/api/status"):
                break
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    else:
        raise SystemExit("Backend start niet; zie " + TMP)
    start([PY, "simulator.py", "--stil", "--snelheid", str(SNELHEID), "--start", START, "--dagen", "1",
           "--broker", "127.0.0.1", "--poort", str(MQTT_POORT)], os.path.join(APP, "simulator"),
          MQTT_GEBRUIKER="simulator", MQTT_WACHTWOORD=WW_SIM)
    # wachten tot alle vier de bakken een voorspelling hebben (min. 10 winkelminuten data)
    for _ in range(120):
        try:
            b = api("/api/bakken")
            if len(b) >= 4 and all(v.get("voorspelling") for v in b.values()):
                return
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)


class NieuweWeegschaal(threading.Thread):
    """Weegschaal 05 (onder de witloof) die net geïnstalleerd is en metingen begint te sturen."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()

    def run(self):
        c = mqtt.Client(client_id="weegschaal-05")
        c.username_pw_set("simulator", WW_SIM)     # demo: de simulatorgebruiker mag voor elke weegschaal spreken
        c.connect("127.0.0.1", MQTT_POORT)
        c.loop_start()
        gewicht = 6600.0
        while not self.stop.is_set():
            try:
                ts = api("/api/status")["simulatietijd"]
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
                continue
            gewicht = max(300.0, gewicht - 9.0)
            c.publish("gramiq/weegschaal/05", json.dumps(
                {"bak_id": "05", "gewicht_gram": round(gewicht, 1), "timestamp": ts}))
            time.sleep(0.4)
        c.loop_stop()
        c.disconnect()


# ------------------------------------------------------------------ regie
CURSOR_JS = """
(() => {
  const maak = () => {
    if (document.getElementById('__cursor')) return;
    const c = document.createElement('div');
    c.id = '__cursor';
    c.style.cssText = 'position:fixed;left:-50px;top:-50px;width:26px;height:26px;border-radius:50%;' +
      'background:rgba(41,128,185,.28);border:2px solid #2980b9;pointer-events:none;z-index:2147483647;' +
      'transform:translate(-50%,-50%);transition:transform .12s, background .12s';
    document.body.appendChild(c);
    document.addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    document.addEventListener('mousedown', () => { c.style.transform = 'translate(-50%,-50%) scale(.65)'; c.style.background = 'rgba(41,128,185,.55)'; }, true);
    document.addEventListener('mouseup', () => { c.style.transform = 'translate(-50%,-50%)'; c.style.background = 'rgba(41,128,185,.28)'; }, true);
  };
  if (document.body) maak(); else document.addEventListener('DOMContentLoaded', maak);
})();
"""

ONDERTITEL_JS = """
([stap, titel, tekst]) => {
  let o = document.getElementById('__ondertitel');
  if (!o) {
    o = document.createElement('div');
    o.id = '__ondertitel';
    o.style.cssText = 'position:fixed;left:50%;bottom:34px;transform:translateX(-50%);max-width:1100px;width:calc(100% - 120px);' +
      'background:rgba(20,30,40,.88);color:#fff;border-radius:14px;padding:16px 26px;z-index:2147483646;' +
      'font-family:Segoe UI,Arial,sans-serif;box-shadow:0 10px 30px rgba(0,0,0,.25);transition:opacity .3s;pointer-events:none';
    document.body.appendChild(o);
  }
  o.style.opacity = titel ? '1' : '0';
  o.innerHTML = '';
  if (!titel) return;
  const kop = document.createElement('div');
  kop.style.cssText = 'font-size:22px;font-weight:700;display:flex;gap:12px;align-items:center';
  if (stap) {
    const s = document.createElement('span');
    s.textContent = stap;
    s.style.cssText = 'background:#27ae60;border-radius:8px;padding:2px 10px;font-size:18px';
    kop.appendChild(s);
  }
  kop.appendChild(document.createTextNode(titel));
  o.appendChild(kop);
  if (tekst) {
    const t = document.createElement('div');
    t.textContent = tekst;
    t.style.cssText = 'font-size:17px;opacity:.88;margin-top:5px;line-height:1.4';
    o.appendChild(t);
  }
}
"""


def kaart(titel, regels, voet=""):
    li = "".join(f"<li>{r}</li>" for r in regels)
    return f"""<!doctype html><html lang="nl"><meta charset="utf-8"><body style="margin:0;height:100vh;display:grid;
place-items:center;background:linear-gradient(150deg,#1e3d2f,#2c3e50);font-family:Segoe UI,Arial,sans-serif;color:#fff">
<div style="max-width:980px;padding:40px">
<div style="font-size:64px">⚖️</div>
<h1 style="font-size:52px;margin:6px 0 10px">{titel}</h1>
<ul style="font-size:24px;line-height:1.7;opacity:.92;padding-left:28px;margin:0">{li}</ul>
<p style="margin-top:26px;font-size:17px;opacity:.6">{voet}</p></div></body></html>"""


TITEL = kaart("GramIQ in productie", [
    "Een werkdag op de groenteafdeling van het pilotfiliaal",
    "Dashboard op de tablet, weegschalen onder elke bak",
    "Afgespeeld op echte verkoopdata van een zaterdag (juni 2023)",
], "Demo-opstelling met dezelfde beveiliging als in productie: aanmelden, rechten per weegschaal, beheerderscode")
SLOT = kaart("Klaar voor de pilot", [
    "Aanmelden, TLS en rechten per weegschaal",
    "Mens beslist: elke bestelling bevestigd, afwijkingen met reden",
    "AI-Ops bewaakt de kwaliteit na de livegang",
    "AVG: geen persoonsgegevens · AI Act: minimaal risico",
], "GramIQ · van POC naar MVP")


def main():
    print("Opstelling starten (broker, backend, simulator) ...")
    opstelling()
    nieuwe = NieuweWeegschaal()
    ruwe_video = os.path.join(TMP, "video")
    titel_png, slot_png = os.path.join(TMP, "titel.png"), os.path.join(TMP, "slot.png")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        # titel- en slotkaart als beeld (de schermopname van set_content-pagina's vult het beeld niet)
        kaarten = browser.new_context(viewport={"width": 1536, "height": 864}, device_scale_factor=1.25)
        kp = kaarten.new_page()
        kp.set_content(TITEL)
        kp.screenshot(path=titel_png)
        kp.set_content(SLOT)
        kp.screenshot(path=slot_png)
        kaarten.close()

        t_opname = time.monotonic()
        # de schermopname werkt in CSS-pixels: opnemen op 1536x864, ffmpeg schaalt op naar 1920x1080
        ctx = browser.new_context(viewport={"width": 1536, "height": 864}, device_scale_factor=1,
                                  record_video_dir=ruwe_video, record_video_size={"width": 1536, "height": 864},
                                  locale="nl-BE")
        ctx.add_init_script(CURSOR_JS)
        page = ctx.new_page()
        page.mouse.move(768, 600)

        def zeg(stap, titel, tekst="", wacht=0.0):
            page.evaluate(ONDERTITEL_JS, [stap, titel, tekst])
            time.sleep(wacht)

        def naar(locator, klik=True, wacht=0.6):
            locator.scroll_into_view_if_needed()
            b = locator.bounding_box()
            page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=28)
            time.sleep(0.25)
            if klik:
                page.mouse.down(); time.sleep(0.08); page.mouse.up()
            time.sleep(wacht)

        def typ(locator, tekst):
            naar(locator)
            locator.press_sequentially(tekst, delay=85)

        def scroll_naar(locator, extra=-140):
            y = locator.evaluate("e => e.getBoundingClientRect().top + window.scrollY")
            page.evaluate(f"window.scrollTo({{top: {y + extra}, behavior: 'smooth'}})")
            time.sleep(1.4)

        # 1. aanmelden
        page.goto(URL)
        page.get_by_label("Gebruiker").wait_for()
        time.sleep(0.3)
        begin = time.monotonic() - t_opname      # alles daarvoor (lege pagina) wordt weggeknipt
        zeg("1", "Aanmelden met de filiaallogin",
            "Eén gedeelde login per filiaal. GramIQ houdt niet bij wie zich aanmeldt (AVG, AI Act).", 2.5)
        typ(page.get_by_label("Gebruiker"), GEBRUIKER)
        typ(page.get_by_label("Wachtwoord"), "groenten")
        naar(page.get_by_role("button", name="Aanmelden"), wacht=1.2)
        zeg("1", "Fout wachtwoord? Dan kom je er niet in",
            "Na 10 foute pogingen per minuut wordt elke poging een minuut geweigerd (bescherming tegen raden).", 3.2)
        typ(page.get_by_label("Wachtwoord"), WACHTWOORD)
        naar(page.get_by_role("button", name="Aanmelden"), wacht=0.3)
        page.get_by_text("Bestelvoorstel").first.wait_for(timeout=15000)
        time.sleep(1.0)

        # 2. live bakken
        zeg("2", "Elke bak wordt live gewogen",
            "Hoeveel ligt er nog, en wanneer is de bak leeg? De kleur zegt wat je moet doen.", 4.0)
        naar(page.get_by_text("Bak 02 ·").first, wacht=1.2)
        naar(page.get_by_text("Bak 04 ·").first, wacht=0.8)
        zeg("2", "De AI voorspelt wanneer de bak leeg is, met een marge",
            "Groen = in orde · oranje = binnenkort bijvullen · rood = nu bijvullen. De voorspelling stuurt elke minuut bij.", 5.0)
        naar(page.get_by_text("Bak 01 ·").first, wacht=0.5)
        scroll_naar(page.get_by_text("Gewicht en voorspelling").first)
        zeg("2", "Klik op een bak voor het verloop",
            "Blauw: gemeten gewicht (bijvullen = sprong omhoog). Oranje: hoeveel minuten nog tot leeg.", 5.0)

        # 3. bestelling
        scroll_naar(page.get_by_text("Bestelvoorstel voor").first, extra=-90)
        zeg("3", "Het bestelvoorstel: de AI stelt voor, de medewerker beslist",
            "Berekend om 4u 's nachts: genoeg voor 8 op de 10 dagen, plus het normale bederf. GramIQ bestelt zelf niets.", 5.0)
        rij02 = page.locator("tr", has=page.get_by_label("Bestelling bak 02 in kg"))
        naar(rij02.get_by_role("button", name="Bevestig"), wacht=1.6)
        zeg("3", "Feestdag op komst? De medewerker weet iets wat de AI niet weet",
            "Meer bestellen mag. Bij meer dan 10% verschil kies je een reden uit een vaste lijst: zo leert GramIQ wat het mist.", 2.5)
        kg01 = page.get_by_label("Bestelling bak 01 in kg")
        naar(kg01, wacht=0.2)
        kg01.select_text()
        kg01.press_sequentially("45", delay=160)
        time.sleep(0.8)
        reden = page.get_by_label("Reden afwijking bak 01")
        naar(reden, klik=False, wacht=0.3)
        reden.select_option("feestdag_of_actie")
        time.sleep(1.0)
        naar(page.locator("tr", has=page.get_by_label("Reden afwijking bak 01")).get_by_role("button", name="Bevestig"),
             wacht=2.5)

        # 4. AI-Ops
        scroll_naar(page.get_by_text("Kwaliteit van de AI").first, extra=-60)
        zeg("4", "AI-Ops: de AI wordt elke dag gecontroleerd",
            "Elke voorspelling wordt achteraf vergeleken met wat echt gebeurde. Een alarm gaat naar de beheerder in Teams.", 5.5)
        naar(page.get_by_text("Medewerkers beslissen").first, klik=False)
        zeg("4", "Ook het menselijk toezicht wordt opgevolgd",
            "Hoe vaak passen medewerkers het voorstel aan, en waarom? Enkel totalen, nooit per persoon.", 5.0)

        # 5. beheer: nieuwe weegschaal
        nieuwe.start()
        page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        time.sleep(1.2)
        zeg("5", "Er komt een nieuwe weegschaal onder de witloof",
            "Ze meldt zich vanzelf aan bij de eerste meting. De beheerder koppelt ze aan het product.", 2.0)
        naar(page.get_by_role("link", name="Beheer"), wacht=1.5)
        page.get_by_label("Product op weegschaal 05").wait_for(timeout=15000)
        zeg("5", "Weegschaal 05 staat er al, maar nog zonder product", "", 2.5)
        typ(page.get_by_label("Naam", exact=True), "Witloof")
        typ(page.get_by_label("Gewicht per stuk (g)"), "150")
        typ(page.get_by_label("Volle bak (g)"), "8000")
        naar(page.get_by_role("button", name="Product toevoegen"), wacht=1.6)
        zeg("5", "Zonder beheerderscode lukt het niet",
            "Medewerkers kunnen bestellen, maar de opstelling niet wijzigen (gescheiden rechten).", 1.0)
        page.get_by_text("Beheerderscode vereist of fout").first.wait_for(timeout=5000)
        time.sleep(2.2)
        scroll_naar(page.get_by_text("Beheerderscode").first, extra=-120)
        typ(page.get_by_placeholder("enkel voor de beheerder"), BEHEERCODE)
        scroll_naar(page.get_by_role("button", name="Product toevoegen"), extra=-300)
        naar(page.get_by_role("button", name="Product toevoegen"), wacht=1.6)
        zeg("5", "Product toegevoegd: nu koppelen aan weegschaal 05", "", 1.0)
        scroll_naar(page.get_by_label("Product op weegschaal 05"), extra=-260)
        keuze = page.get_by_label("Product op weegschaal 05")
        naar(keuze, klik=False, wacht=0.3)
        keuze.select_option(label="Witloof")
        time.sleep(0.8)
        naar(page.locator("tr", has=page.get_by_label("Product op weegschaal 05")).get_by_role("button", name="Opslaan"),
             wacht=1.5)
        scroll_naar(page.get_by_role("heading", name="Logboek"), extra=-200)
        zeg("5", "Elke wijziging komt in het logboek",
            "Wat er veranderde en wanneer: nodig voor support en audit.", 4.0)

        # 6. terug naar de winkel
        page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        time.sleep(1.0)
        naar(page.get_by_role("link", name="Live winkel"), wacht=1.0)
        page.get_by_text("Bak 05 ·").first.wait_for(timeout=20000)
        naar(page.get_by_text("Bak 05 ·").first, klik=False)
        zeg("6", "De nieuwe bak staat meteen op het dashboard",
            "Voor een nieuw product rekent GramIQ eerst met de simpele regel, tot het model hertraind is op de kassadata.", 5.0)

        # 7. afmelden
        naar(page.get_by_role("button", name="Afmelden"), wacht=1.5)
        zeg("7", "Afmelden, of automatisch na 12 uur", "De sessie wordt meteen ongeldig op de server.", 3.5)

        nieuwe.stop.set()
        video = page.video
        ctx.close()
        browser.close()
        webm = video.path()

    print("Monteren en omzetten naar mp4 ...")
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    v = "scale=1920:1080:flags=lanczos,fps=30,format=yuv420p,setsar=1"
    filt = (f"[0:v]{v},fade=t=out:st=5.0:d=0.5[a];"
            f"[1:v]{v},fade=t=in:d=0.4[b];"
            f"[2:v]{v},fade=t=in:d=0.6[c];"
            "[a][b][c]concat=n=3:v=1:a=0[uit]")
    subprocess.run([ff, "-y", "-loglevel", "error",
                    "-loop", "1", "-t", "5.5", "-i", titel_png,
                    "-ss", f"{begin:.2f}", "-i", webm,
                    "-loop", "1", "-t", "6.5", "-i", slot_png,
                    "-filter_complex", filt, "-map", "[uit]", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", UIT], check=True)
    print("Klaar:", UIT)


if __name__ == "__main__":
    try:
        main()
    finally:
        for p in reversed(processen):
            p.terminate()
        for p in processen:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(TMP, ignore_errors=True)
