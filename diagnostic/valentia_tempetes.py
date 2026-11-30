"""Diagnostic ponctuel : Valentia (VAL, Irlande, publié sans embargo) peut-il remplacer Hartland (HAD, embargo de
10 jours) dans le calcul « Maintenant » (sol.py) ? On rejoue deux tempêtes où Hartland est disponible (données
définitives) et on compare, toutes les 30 min, le courant par poste dans trois cas :
  A. les 6 observatoires réels (référence) ;
  B. Hartland absent, remplacé comme aujourd'hui par l'observatoire disponible le plus proche (sans Valentia) ;
  C. Hartland absent, Valentia parmi les remplaçants (le plus proche de Hartland).
Écrit diagnostic/valentia_tempetes.txt."""
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sol  # noqa: E402

URL = ("https://imag-data.bgs.ac.uk/GIN_V1/GINServices?Request=GetData&format=iaga2002&observatoryIagaCode={o}"
       "&samplesPerDay=minute&dataStartDate={d}&dataDuration={n}&publicationState=best-avail&orientation=native")
OBS = ["HAD", "DOU", "CLF", "FUR", "EBR", "SPT", "WNG", "SFS", "VAL"]
TEMPETES = [("10-11 mai 2024", "2024-05-10", 2, datetime(2024, 5, 10, 17, 0), datetime(2024, 5, 11, 3, 0)),
            ("29-31 octobre 2003", "2003-10-29", 3, datetime(2003, 10, 29, 6, 0), datetime(2003, 10, 31, 0, 0))]


def lire(url):
    err = ""
    for k in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "veille-cig-france (projet etudiant IPSA)"})
            return urllib.request.urlopen(req, timeout=180).read().decode("utf-8", "replace")
        except Exception as e:
            err = str(e)
            time.sleep(5)
    return "ERREUR " + err


out = []
for nom, d0, n, t1, t2 in TEMPETES:
    m = {o: sol.lire_xy(lire(URL.format(o=o, d=d0, n=n))) for o in OBS}
    out.append(f"== {nom} : minutes disponibles " + ", ".join(f"{o} {len(v)}" for o, v in m.items()))
    rem_sans_val = dict(sol.REMPLACANTS)
    lignes, err_b, err_c, nat = [], [], [], []
    t = t1.replace(tzinfo=timezone.utc)
    while t <= t2.replace(tzinfo=timezone.utc):
        coupe = {o: {k: v for k, v in mm.items() if k <= t} for o, mm in m.items()}
        sol.REMPLACANTS = {k: v for k, v in rem_sans_val.items() if k != "VAL"}
        a = sol.calculer({o: v for o, v in coupe.items() if o != "VAL"})
        b = sol.calculer({o: (v if o != "HAD" else {}) for o, v in coupe.items() if o != "VAL"})
        sol.REMPLACANTS = {**{k: v for k, v in rem_sans_val.items()}, "VAL": (51.933, -10.25)}
        c = sol.calculer({o: (v if o != "HAD" else {}) for o, v in coupe.items()})
        if a["max"] >= 1:                                       # on ne juge que les instants où il se passe quelque chose
            eb = [abs(x - y) for x, y in zip(b["I"], a["I"])]
            ec = [abs(x - y) for x, y in zip(c["I"], a["I"])]
            err_b.append(sum(eb) / len(eb)); err_c.append(sum(ec) / len(ec))
            nat.append((a["max"], b["max"], c["max"]))
            lignes.append(f"{t:%d/%m %H:%M}  max national A {a['max']:6.1f} A ({a['lieu_max']}) | "
                          f"B {b['max']:6.1f} A ({b['lieu_max']}, HAD <- {b['remplacants'].get('HAD')}) | "
                          f"C {c['max']:6.1f} A ({c['lieu_max']}, HAD <- {c['remplacants'].get('HAD')})")
        t += timedelta(minutes=30)
    out += lignes
    if nat:
        mx = max(nat)
        out.append(f"-- pic de la tempête : A {mx[0]:.1f} A, B {max(x[1] for x in nat):.1f} A, C {max(x[2] for x in nat):.1f} A")
        out.append(f"-- erreur moyenne par poste et par instant, par rapport à A : B {sum(err_b)/len(err_b):.2f} A, "
                   f"C {sum(err_c)/len(err_c):.2f} A ({len(nat)} instants)")
    sol.REMPLACANTS = rem_sans_val
Path(__file__).with_suffix(".txt").write_text("\n".join(out) + "\n")
print("\n".join(out))
