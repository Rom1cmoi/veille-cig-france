"""Diagnostic ponctuel : quel observatoire peut remplacer Hartland (HAD, embargo de 10 jours) pour le nord-ouest ?
Pour chaque candidat : embargo annoncé (GetCapabilities), position, minutes valides et dernière minute publiée sur
les 3 derniers jours, retard médian de publication. Écrit diagnostic/remplacant_had.txt."""
import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone

B = "https://imag-data.bgs.ac.uk/GIN_V1/GINServices?"
CANDIDATS = ["VAL", "ESK", "LER", "STT", "DOU", "CLF", "HAD"]   # Valentia, Eskdalemuir, Lerwick, Sao Teotonio ; témoins


def lire(url):
    err = ""
    for k in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "veille-cig-france (projet etudiant IPSA)"})
            return urllib.request.urlopen(req, timeout=120).read().decode("utf-8", "replace")
        except Exception as e:
            err = str(e)
            time.sleep(5)
    return "ERREUR " + err


now = datetime.now(timezone.utc)
out = [f"Diagnostic du {now:%Y-%m-%d %H:%M} UTC"]
cap = lire(B + "Request=GetCapabilities&format=json")
try:
    obs = {o["IagaCode"]: o for o in json.loads(cap)["ObservatoryList"]}
except Exception:
    obs = {}
    for blk in cap.split("{")[1:]:
        try:
            o = json.loads("{" + blk.split("}")[0] + "}")
            obs[o["IagaCode"]] = o
        except Exception:
            pass
d0 = (now - timedelta(days=2)).strftime("%Y-%m-%d")
for c in CANDIDATS:
    o = obs.get(c, {})
    t = lire(B + f"Request=GetData&format=iaga2002&observatoryIagaCode={c}&samplesPerDay=minute&dataStartDate={d0}"
               f"&dataDuration=3&publicationState=best-avail&orientation=native")
    n, der = 0, None
    for l in t.splitlines():
        x = l.split()
        if len(x) >= 6 and len(x[0]) == 10 and x[0][4] == "-":
            try:
                a, b = float(x[3]), float(x[4])
            except ValueError:
                continue
            if abs(a) < 88888 and abs(b) < 88888:
                n += 1
                der = x[0] + "T" + x[1][:5]
    retard = (now - datetime.fromisoformat(der + ":00+00:00")).total_seconds() / 60 if der else None
    out.append(f"{c} {o.get('Name', '?')} ({o.get('Latitude')}, {o.get('Longitude')}) : embargo "
               f"{o.get('DataEmbargoHours')} h ; {n} minutes valides depuis {d0} ; dernière {der} "
               f"(retard {retard:.0f} min)" if retard is not None else
               f"{c} {o.get('Name', '?')} : embargo {o.get('DataEmbargoHours')} h ; aucune donnée depuis {d0} "
               f"({t[:120] if t.startswith('ERREUR') else 'réponse vide'})")
open("diagnostic/remplacant_had.txt", "w").write("\n".join(out) + "\n")
print("\n".join(out))
