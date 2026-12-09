"""Format du fichier NOAA des probabilités d'éruption (premières et dernières lignes)."""
import json, urllib.request
d = json.loads(urllib.request.urlopen("https://services.swpc.noaa.gov/json/solar_probabilities.json", timeout=30).read())
print("PROBA", len(d), "lignes | première :", d[0], "| dernière :", d[-1])
