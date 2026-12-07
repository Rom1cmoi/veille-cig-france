"""Quels satellites L1 le flux RTSW de la NOAA contient-il en ce moment ? (ACE est-il encore utilisable ?)
Lecture seule : compte, pour chaque satellite, les minutes présentes, celles marquées actives, et les grandeurs
renseignées sur les dernières 24 h du flux. Sortie : affichage dans le journal du workflow."""
import json
import urllib.request
from collections import defaultdict

for nom, url, champs in (("vent", "https://services.swpc.noaa.gov/json/rtsw/rtsw_wind_1m.json",
                          ["proton_speed", "proton_density", "proton_temperature"]),
                         ("champ", "https://services.swpc.noaa.gov/json/rtsw/rtsw_mag_1m.json",
                          ["bt", "bz_gsm", "by_gsm"])):
    req = urllib.request.Request(url, headers={"User-Agent": "veille-cig-france (projet etudiant)"})
    donnees = json.loads(urllib.request.urlopen(req, timeout=60).read())
    stats = defaultdict(lambda: defaultdict(int))
    debut, fin = {}, {}
    for e in donnees:
        s = e.get("source")
        stats[s]["minutes"] += 1
        stats[s]["actives"] += bool(e.get("active"))
        for c in champs:
            stats[s][c] += e.get(c) is not None
        t = e.get("time_tag")
        debut[s], fin[s] = min(debut.get(s, t), t), max(fin.get(s, t), t)
    print(f"== {nom} : {len(donnees)} lignes")
    for s, d in sorted(stats.items(), key=lambda x: str(x[0])):
        print(f"SOURCE {s}: {dict(d)} de {debut[s]} à {fin[s]}")
