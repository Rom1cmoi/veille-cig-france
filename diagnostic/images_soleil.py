"""Diagnostic des sources d'images de la page Soleil (lecture seule) : en-têtes CORS et cache, fraîcheur,
temps de réponse. Sortie : journal du workflow."""
import time
import urllib.request

URLS = [
    "https://services.swpc.noaa.gov/images/animations/lasco-c3/",
    "https://services.swpc.noaa.gov/images/animations/lasco-c2/",
    "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0193.jpg",
    "https://api.helioviewer.org/v2/takeScreenshot/?date=2026-12-07T02:00:00Z&imageScale=29.25&layers=%5BSOHO,LASCO,C3,white-light,1,100%5D&x0=0&y0=0&width=600&height=600&display=true&watermark=false",
    "https://api.helioviewer.org/v2/takeScreenshot/?date=2026-12-07T02:00:00Z&imageScale=3.60&layers=%5BSDO,AIA,AIA,193,1,100%5D&x0=0&y0=0&width=600&height=600&display=true&watermark=false",
    "https://api.helioviewer.org/v2/getClosestImage/?date=2026-12-08T17:00:00Z&sourceId=5",
    "https://services.swpc.noaa.gov/products/animations/lasco-c3.json",
    "https://services.swpc.noaa.gov/products/animations/suvi-primary-195.json",
]
for u in URLS:
    req = urllib.request.Request(u, headers={"User-Agent": "veille-cig-france (projet etudiant)", "Origin": "https://rom1cmoi.github.io"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            corps = r.read()
            h = r.headers
            print(f"URL {u[:110]}\n  {r.status} {len(corps)} o en {time.time()-t0:.1f} s | CORS={h.get('Access-Control-Allow-Origin')} | "
                  f"cache={h.get('Cache-Control')} | expires={h.get('Expires')} | modif={h.get('Last-Modified')} | type={h.get('Content-Type')}")
            if b"lasco" in corps[:100000] and u.endswith("/"):
                import re
                f = sorted(set(re.findall(rb"\d{8}_\d{4}_c[23]_512\.jpg", corps)))
                print(f"  {len(f)} images 512, de {f[0].decode() if f else '-'} à {f[-1].decode() if f else '-'}")
            if u.endswith(".json"):
                print("  début :", corps[:300])
    except Exception as e:
        print(f"URL {u[:110]}\n  ÉCHEC en {time.time()-t0:.1f} s : {e}")
