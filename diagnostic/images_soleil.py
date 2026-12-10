"""Flux X du GOES chez la NOAA : présence, satellites, dernières valeurs (cause d'un « Soleil : indisponible »)."""
import json, urllib.request
from collections import Counter
for f in ("xrays-6-hour.json", "xrays-1-day.json"):
    for sat in ("primary", "secondary"):
        u = f"https://services.swpc.noaa.gov/json/goes/{sat}/{f}"
        try:
            d = json.loads(urllib.request.urlopen(u, timeout=30).read())
            x = [e for e in d if e.get("energy") == "0.1-0.8nm"]
            ok = [e for e in x if e.get("flux") not in (None, 0)]
            print(f"XRAY {sat}/{f}: {len(d)} lignes, {len(x)} en 0,1-0,8 nm, {len(ok)} avec flux | satellites {dict(Counter(e.get('satellite') for e in d))}"
                  f" | de {d[0].get('time_tag') if d else '-'} à {d[-1].get('time_tag') if d else '-'} | dernière : {x[-1] if x else None}")
        except Exception as e:
            print(f"XRAY {sat}/{f}: échec {e}")
