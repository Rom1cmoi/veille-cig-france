"""
Téléchargement de deux catalogues de référence, pour vérifier hors ligne la détection par étapes (note FEDOME) :
  - liste des CME observées près de la Terre de Richardson et Cane (ICME, 1996 à aujourd'hui) ;
  - chocs interplanétaires observés en 2024 (NASA CCMC, base DONKI).
Téléchargement seul, pas de calcul. Sortie : diagnostic/archives/
"""
import json
import socket
import urllib.request
from pathlib import Path

SORTIE = Path(__file__).parent / "archives"
SORTIE.mkdir(exist_ok=True)

# Les machines de GitHub n'ont pas d'IPv6 : on force l'IPv4 (le serveur de la CCMC annonce une adresse IPv6).
_orig = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, *a, **k: _orig(host, port, socket.AF_INET, *a, **k)


def lire(url):
    req = urllib.request.Request(url, headers={"User-Agent": "veille-cig-france (projet etudiant)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


# La liste de Richardson et Cane a déjà été récupérée (archives/icme_richardson_cane.html).
# Chocs 2024 : la requête sur l'année entière est refusée (HTTP 400) ; on demande mois par mois, chocs vus près
# de la Terre, tous catalogues.
import urllib.error
chocs = []
for mois in range(1, 13):
    fin = "2024-12-31" if mois == 12 else f"2024-{mois + 1:02d}-01"
    url = (f"https://ccmc.gsfc.nasa.gov/DONKI-API/get/IPS?startDate=2024-{mois:02d}-01&endDate={fin}"
           "&location=Earth&catalog=ALL")
    try:
        chocs += json.loads(lire(url) or b"[]")
    except urllib.error.HTTPError as e:
        print(mois, "refusé :", e, e.read()[:300])
    except Exception as e:
        print(mois, "injoignable :", e)
(SORTIE / "ips_2024.json").write_text(json.dumps(chocs, indent=1))
print("ips_2024.json :", len(chocs), "chocs")
