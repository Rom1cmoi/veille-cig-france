"""Captures du site en service et image SDO pour le rapport (aucune modification du site)."""
import os, traceback, urllib.request
from playwright.sync_api import sync_playwright


def main():
    D = "diagnostic/rapport"
    os.makedirs(D, exist_ok=True)
    for nom, u in (("sdo_171", "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0171.jpg"),
                   ("sdo_304", "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0304.jpg")):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60)
            open(f"{D}/{nom}.jpg", "wb").write(r.read()); print(nom, r.headers.get("Last-Modified"))
        except Exception as e:
            print(nom, "échec", e)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for onglet in ("soleil", "telecom", "cig", "sat", "glossaire"):
            c = b.new_context(viewport={"width": 1280, "height": 1000}, device_scale_factor=2)
            c.add_init_script("try{localStorage.setItem('veille-aud','pro')}catch(e){}")
            pg = c.new_page()
            pg.goto(f"https://rom1cmoi.github.io/veille-cig-france/?r=1#{onglet}", wait_until="load")
            pg.wait_for_timeout(25000)
            if onglet == "sat":
                try:
                    f = [x for x in pg.frames if "satellites" in x.url][0]
                    f.fill("#recherche", "ISS (ZARYA)"); pg.wait_for_timeout(12000)
                    f.click("#resultats li >> nth=0"); pg.wait_for_timeout(20000)
                except Exception as e:
                    print("sat", str(e)[:200])
            pg.screenshot(path=f"{D}/{onglet}.png")
            print(onglet, pg.inner_text(".etat").replace("\n", " | "))
            c.close()
        b.close()


os.makedirs("diagnostic/rapport", exist_ok=True)
try:
    main(); trace = "ok"
except Exception:
    trace = traceback.format_exc()
open("diagnostic/rapport/journal.txt", "w").write(trace)
