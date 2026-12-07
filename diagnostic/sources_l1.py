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


# Comparaison minute par minute ACE / SOLAR-1 sur les minutes communes (même grandeur, même instant).
def table(url):
    req = urllib.request.Request(url, headers={"User-Agent": "veille-cig-france (projet etudiant)"})
    t = defaultdict(dict)
    for e in json.loads(urllib.request.urlopen(req, timeout=60).read()):
        t[e.get("source")][e["time_tag"][:16]] = e
    return t


def mediane(x):
    x = sorted(x)
    return x[len(x) // 2] if x else float("nan")


def correlation(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return cov / (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5


for url, champs in (("https://services.swpc.noaa.gov/json/rtsw/rtsw_wind_1m.json",
                     ["proton_speed", "proton_density", "proton_temperature"]),
                    ("https://services.swpc.noaa.gov/json/rtsw/rtsw_mag_1m.json", ["bt", "by_gsm", "bz_gsm"])):
    t = table(url)
    communes = sorted(set(t["ACE"]) & set(t["SOLAR1"]))
    for c in champs:
        paires = [(t["SOLAR1"][m][c], t["ACE"][m][c]) for m in communes
                  if t["SOLAR1"][m].get(c) is not None and t["ACE"][m].get(c) is not None]
        s, a = [p[0] for p in paires], [p[1] for p in paires]
        print(f"COMPARE {c}: {len(paires)} min communes, médiane SOLAR1 {mediane(s):.4g}, ACE {mediane(a):.4g}, "
              f"écart médian |S-A| {mediane([abs(x - y) for x, y in paires]):.3g}, corrélation {correlation(s, a):.3f}")


# Arbitrage par IMAP (3e satellite) et comparaison en moyennes horaires (échelle utile pour Kp et Dst).
def horaire(t, src, c):
    h = defaultdict(list)
    for m, e in t[src].items():
        if e.get(c) is not None:
            h[m[:13]].append(e[c])
    return {k: sum(v) / len(v) for k, v in h.items() if len(v) >= 30}


for url, champs in (("https://services.swpc.noaa.gov/json/rtsw/rtsw_wind_1m.json", ["proton_speed", "proton_density"]),
                    ("https://services.swpc.noaa.gov/json/rtsw/rtsw_mag_1m.json", ["bt", "bz_gsm"])):
    t = table(url)
    for c in champs:
        H = {s: horaire(t, s, c) for s in ("SOLAR1", "ACE", "IMAP")}
        for a, b in (("SOLAR1", "ACE"), ("SOLAR1", "IMAP"), ("ACE", "IMAP")):
            k = sorted(set(H[a]) & set(H[b]))
            if len(k) >= 5:
                x, y = [H[a][i] for i in k], [H[b][i] for i in k]
                print(f"HORAIRE {c} {a}/{b}: {len(k)} h, médianes {mediane(x):.3g} / {mediane(y):.3g}, "
                      f"corrélation {correlation(x, y):.3f}")
