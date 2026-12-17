"""Interface du serveur de calcul du collègue (densité NRLMSIS) : paramètres acceptés."""
import json, urllib.request
for u in ("https://outil-satellites-api.onrender.com/openapi.json", "https://outil-satellites-api.onrender.com/docs",
          "https://outil-satellites-api.onrender.com/densite?lat=0&lon=0&alt=420&date=2026-12-17T12:00",
          "https://outil-satellites-api.onrender.com/densite?lat=0&lon=0&alt=420&date=2026-12-17T12:00&ap=4&f107=70&f107a=70"):
    try:
        t = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "veille-cig-france"}), timeout=90).read().decode()
        print("API", u[40:], "->", t[:1500].replace("\n", " "))
    except Exception as e:
        print("API", u[40:], "-> échec", e)
