"""
Téléchargement d'archives pour la vérification hors ligne des règles de prévision (note FEDOME) :
  - OMNI2 horaire 1995-2026 (NASA SPDF) : vent solaire à l'arc de choc, Kp et Dst, heure par heure ;
  - OMNI haute résolution 5 min, année 2024 : pour rejouer la détection des chocs ;
  - catalogue des chocs interplanétaires 2024 (NASA CCMC, base DONKI).

Ce script ne fait que télécharger et trier les colonnes utiles. Aucun calcul : l'analyse est faite à part.
Sortie : diagnostic/archives/*.csv.gz et ips_2024.json
"""
import csv
import gzip
import json
import urllib.request
from pathlib import Path

SORTIE = Path(__file__).parent / "archives"
SORTIE.mkdir(exist_ok=True)


def lire(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read().decode("ascii", "replace")


# OMNI2 horaire : format décrit dans https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2.text
# colonnes (numérotées à partir de 1) : 1 année, 2 jour, 3 heure, 9 |B| moyen, 16 By GSM, 17 Bz GSM,
# 23 température, 24 densité, 25 vitesse, 29 pression, 36 champ électrique, 37 bêta, 39 Kp×10, 41 Dst, 50 ap
COL = {"annee": 1, "jour": 2, "heure": 3, "B": 9, "By_gsm": 16, "Bz_gsm": 17, "T": 23, "n": 24, "V": 25,
       "P": 29, "E": 36, "beta": 37, "Kp10": 39, "Dst": 41, "ap": 50}
with gzip.open(SORTIE / "omni2_horaire_1995_2026.csv.gz", "wt", newline="") as f:
    w = csv.writer(f)
    w.writerow(COL)
    for an in range(1995, 2027):
        try:
            texte = lire(f"https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2_{an}.dat")
        except Exception as e:                      # 2026 peut ne pas encore exister
            print(an, "indisponible :", e)
            continue
        nb = 0
        for ligne in texte.splitlines():
            m = ligne.split()
            if len(m) < 50:
                continue
            w.writerow([m[i - 1] for i in COL.values()])
            nb += 1
        print(an, nb, "heures")

# OMNI 5 min, 2024 : format https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/hroformat.txt
# colonnes : 1 année, 2 jour, 3 heure, 4 minute, 14 |B|, 18 By GSM, 19 Bz GSM, 22 vitesse, 26 densité,
# 27 température, 28 pression, 29 champ électrique, 30 bêta, 42 SYM-H
COL5 = {"annee": 1, "jour": 2, "heure": 3, "minute": 4, "B": 14, "By_gsm": 18, "Bz_gsm": 19, "V": 22,
        "n": 26, "T": 27, "P": 28, "E": 29, "beta": 30, "SYMH": 42}
texte = lire("https://spdf.gsfc.nasa.gov/pub/data/omni/high_res_omni/omni_5min2024.asc")
with gzip.open(SORTIE / "omni_5min_2024.csv.gz", "wt", newline="") as f:
    w = csv.writer(f)
    w.writerow(COL5)
    nb = 0
    for ligne in texte.splitlines():
        m = ligne.split()
        if len(m) >= 42:
            w.writerow([m[i - 1] for i in COL5.values()])
            nb += 1
print("OMNI 5 min 2024 :", nb, "lignes")

# Chocs interplanétaires observés en 2024 (CCMC DONKI)
for url in ("https://kauai.ccmc.gsfc.nasa.gov/DONKI/WS/get/IPS?startDate=2024-01-01&endDate=2024-12-31",
            "https://api.nasa.gov/DONKI/IPS?startDate=2024-01-01&endDate=2024-12-31&api_key=DEMO_KEY"):
    try:
        ips = json.loads(lire(url))
    except Exception as e:                          # serveur de la CCMC parfois injoignable depuis GitHub
        print("chocs :", url.split("/")[2], "injoignable :", e)
        continue
    (SORTIE / "ips_2024.json").write_text(json.dumps(ips, indent=1))
    print("chocs 2024 :", len(ips))
    break
