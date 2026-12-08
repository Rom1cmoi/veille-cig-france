"""Retard des images SDO chez Helioviewer : date de l'image la plus proche de maintenant, par canal."""
import json, urllib.request
from datetime import datetime, timezone
now = datetime.now(timezone.utc)
for nom, sid in (("AIA 94", 8), ("AIA 171", 10), ("AIA 193", 11), ("AIA 304", 13), ("HMI continuum", 18), ("LASCO C2", 4), ("LASCO C3", 5)):
    u = f"https://api.helioviewer.org/v2/getClosestImage/?date={now.strftime('%Y-%m-%dT%H:%M:%SZ')}&sourceId={sid}"
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "veille-cig-france"}), timeout=30).read())
        t = datetime.strptime(d["date"][:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        print(f"RETARD {nom}: image du {t:%d/%m %H:%M} UTC, {(now - t).total_seconds() / 60:.0f} min de retard")
    except Exception as e:
        print(f"RETARD {nom}: échec {e}")
