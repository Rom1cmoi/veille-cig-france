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


for nom, url in (#("icme_richardson_cane.html", "https://izw1.caltech.edu/ACE/ASC/DATA/level3/icmetable2.htm"),  (déjà récupéré)
                 ("ips_2024.json", "https://ccmc.gsfc.nasa.gov/DONKI-API/get/IPS?startDate=2024-01-01&endDate=2024-12-31")):
    try:
        contenu = lire(url)
        (SORTIE / nom).write_bytes(contenu)
        print(nom, len(contenu), "octets")
    except Exception as e:
        print(nom, "injoignable :", e)
