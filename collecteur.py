"""
Collecteur temps réel de Veille CIG France.

Toutes les 5 minutes (GitHub Actions), ce script :
  1. lit le vent solaire mesuré à L1 (NOAA SWPC, flux RTSW à la minute : SOLAR-1, DSCOVR, ACE, IMAP) ;
  2. lit le Kp observé et prévu à 3 jours (NOAA SWPC) ;
  3. lit le magnétomètre de Chambon-la-Forêt en quasi temps réel (INTERMAGNET, serveur BGS), et toutes les 10 min
     5 autres observatoires voisins pour calculer le courant induit dans chaque poste sur la dernière heure (sol.py) ;
  4. applique les modèles du rapport (chapitre 4) : vent solaire -> dB/dt et Kp -> dB/dt ;
  5. écrit docs/etat_courant.json (lu par la page) et tient docs/historique.json
     (prévision de chaque heure comparée au dB/dt mesuré ensuite : auto-validation).

Bibliothèque standard uniquement : rien à installer.
Usage :
  python collecteur.py                  # mode normal (internet)
  python collecteur.py --demo           # rejoue le 10 mai 2024 à 16:35 UTC (fichiers de demo/)
"""
import json
import math
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import alertes                                                       # alertes.py, à côté de ce fichier
import bulletins                                                     # bulletins.py, idem
import hpo                                                           # hpo.py (ap30 du GFZ), idem
import sante                                                         # sante.py (sources en panne), idem
import sol                                                           # sol.py, idem
import validation                                                    # validation.py, idem

ICI = Path(__file__).resolve().parent
SORTIE = ICI / "docs"
JOURNAL = ICI / "journal"                    # archives pour la validation sur la durée (non lues par la page)

URL_MAG = "https://services.swpc.noaa.gov/json/rtsw/rtsw_mag_1m.json"
URL_VENT = "https://services.swpc.noaa.gov/json/rtsw/rtsw_wind_1m.json"
URL_KP = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"
# Simulations WSA-ENLIL de la NASA (base DONKI) : CME vues par les coronographes, heure d'arrivée sur Terre
# et Kp estimé selon l'orientation du champ. Nouvelle adresse depuis le 30/09/2026 (l'ancienne kauai.ccmc... redirige).
URL_CME = "https://ccmc.gsfc.nasa.gov/DONKI-API/get/WSAEnlilSimulations?startDate={debut}&endDate={fin}"
CME_CACHE_MIN = 30                     # on ne réinterroge DONKI que toutes les 30 min (quelques simulations par jour)
CME_ERREUR_H = 10                      # erreur typique sur l'heure d'arrivée d'une CME (bilans du CME Scoreboard)
URL_CLF = ("https://imag-data.bgs.ac.uk/GIN_V1/GINServices?Request=GetData&format=iaga2002"
           "&observatoryIagaCode=CLF&samplesPerDay=minute&dataStartDate={debut}&dataDuration=1"
           "&publicationState=best-avail&orientation=native")
# Constat de secours : si Chambon n'a rien publié depuis plus d'une heure, on prend l'observatoire à jour le plus proche,
# Dourbes (300 km au nord), puis Fürstenfeldbruck et Wingst. Plus au nord, ils mesurent en général un dB/dt un peu plus
# fort que Chambon : l'erreur va dans le sens prudent. Le constat de secours ne sert pas à valider la prévision, qui est
# ajustée sur Chambon.
SECOURS_CLF = ["DOU", "FUR", "WNG"]
NOMS_OBS = {"CLF": "Chambon-la-Forêt", "DOU": "Dourbes (Belgique)", "FUR": "Fürstenfeldbruck (Allemagne)",
            "WNG": "Wingst (Allemagne)"}
SECOURS_APRES_MIN = 60

# ---------------------------------------------------------------- modèles du rapport (chapitre 4)
# Vent solaire (version « opérationnelle » : seules les données disponibles à l'instant de la prévision)
# log10(max dB/dt sur l'heure) = c0 + c1 log10(Newell moyen 2 h) + c2 saut de sqrt(P) sur 10 min + c3 sqrt(P) moyen 1 h
# Réajusté le 20/10/2026 sur 41 tempêtes de Kp >= 8- (2000-2026, 1 846 heures), après vérification : le modèle d'origine
# (11 jours de tempête : -0,7237 ; 0,2942 ; 0,2668 ; 0,1258 ; sigma 0,3249) tenait sur les 31 tempêtes qu'il n'avait
# jamais vues (erreur ×1,98, biais ×0,88). Même méthode, validation croisée en laissant une tempête de côté.
COEF_L1 = [-0.5984, 0.2518, 0.2859, 0.1228]
SIGMA_L1 = 0.3040                      # écart type en validation croisée (dex), 41 tempêtes
# Kp : log10(max dB/dt sur 3 h) = a + b Kp
KP_A, KP_B, KP_SIGMA = -0.1123, 0.2124, 0.2642
SIGMA_KP_PREVU = 1.0                   # incertitude supposée d'un Kp prévu (± 1 point)
Z90 = 1.2816                           # quantile 90 % de la loi normale
SEUIL_CHOC = 0.6                       # saut de sqrt(P) sur 10 min (nPa^0.5) qui signale un choc
SEUIL_CHOC_V = 20.0                    # ... confirmé par un saut de vitesse (km/s), critère usuel des catalogues
                                       # de chocs : une pointe de densité isolée (bruit) ne fait pas sauter V
SEUIL_CHOC_B = 1.2                     # ... et par un champ magnétique au moins 1,2 fois plus fort, autre critère des
                                       # catalogues : un défaut du plasma (instrument séparé) ne touche pas le champ
BORD_MIN = 2                           # dernières minutes reçues, provisoires, ignorées pour les sauts (voir analyse_l1)
# Domaine d'ajustement du modèle L1 (231 heures d'orage, calc/t3_heures.csv) : on n'extrapole pas au-delà.
# Sans cette borne, une pression de 200 nPa (bruit de mesure le 10/10/2026) donnait 1 200 nT/min au P90.
MAX_RACINE_P, MAX_SAUT, MAX_NEWELL = 7.1, 3.8, 1.3e5
# Calibrage par temps calme. Ajusté sur des jours d'orage, le modèle L1 surestime d'un facteur 2 quand il prévoit
# peu : en 2024, sous 5 nT/min prévus (92 % des heures), on mesure 0,5 fois la prévision, très régulièrement ; à
# partir de 10 nT/min prévus, le rapport revient autour de 1 mais change d'une tempête à l'autre (de ×0,4 à ×1,8),
# donc on n'y touche pas. On multiplie donc la médiane prévue par 0,5 sous 4 nT/min, puis par un facteur qui remonte
# progressivement (linéaire en log) jusqu'à 1 à 10 nT/min. Bornes et facteur ajustés sur l'année 2024 rejouée
# (8215 h : écart type de l'erreur 0,372 -> 0,227 dex), contrôlés sur le direct d'octobre 2026 (138 h : 0,429 -> 0,347).
# Au-dessus de 10 nT/min la prévision est inchangée : le P90 n'est modifié que sous 26 nT/min, et aucun seuil
# d'alerte (68 nT/min) ni le seuil de 30 nT/min des scores ne peut être touché.
CALIB_FACTEUR, CALIB_BAS, CALIB_HAUT = 0.5, 4.0, 10.0


# ---------------------------------------------------------------- petites fonctions utilitaires
def lire_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "veille-cig-france (projet etudiant IPSA)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def date(s):
    """Texte ISO -> datetime UTC (accepte '2026-10-06T11:11:02', '...Z', '2026-10-06 11:11:00.000')."""
    s = s.strip().replace("Z", "").replace(" ", "T")
    return datetime.fromisoformat(s[:19]).replace(tzinfo=timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def moyenne(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def arrondi(x, n=2):
    return None if x is None else round(x, n)


# ---------------------------------------------------------------- 1. vent solaire à L1
def minutes_actives(enregistrements, champs):
    """Garde, minute par minute, le satellite marqué « actif » par la NOAA (sinon le premier disponible)."""
    par_minute = {}
    for e in enregistrements:
        if any(e.get(c) is None for c in champs):
            continue
        t = date(e["time_tag"]).replace(second=0)
        deja = par_minute.get(t)
        if deja is None or (e.get("active") and not deja.get("active")):
            par_minute[t] = e
    return par_minute


def blocs_5min(serie):
    """{minute: valeur} -> {début de bloc de 5 min: moyenne}, comme les données OMNI du rapport."""
    blocs = {}
    for t, v in serie.items():
        b = t.replace(minute=t.minute - t.minute % 5)
        blocs.setdefault(b, []).append(v)
    return {b: sum(v) / len(v) for b, v in sorted(blocs.items())}


def newell(V, by, bz):
    """Fonction de couplage de Newell et al. (2007)."""
    bt = math.hypot(by, bz)
    theta = math.atan2(by, bz)
    return V ** (4 / 3) * bt ** (2 / 3) * abs(math.sin(theta / 2)) ** (8 / 3)


def mediane_glissante(serie, demi=2):
    """Médiane sur 5 minutes centrées (2 avant, 2 après ; moins aux bords).

    Le plasma de SOLAR-1 donne des minutes isolées fausses, où vitesse et densité sautent ensemble (par exemple
    n = 560 cm⁻³ entre deux minutes à 100, ou +27 km/s et ×1,8 en densité toutes les 3 minutes le 11/10/2026).
    Sans filtre, chacune passait pour un choc. La médiane efface une minute isolée mais garde un vrai saut, qui
    dure : après un choc, le vent reste rapide et dense.
    """
    t = sorted(serie)
    return {t[i]: sorted(serie[x] for x in t[max(0, i - demi):i + demi + 1])[len(t[max(0, i - demi):i + demi + 1]) // 2]
            for i in range(len(t))}


def calibrer(dbdt):
    """Médiane prévue brute -> médiane calibrée (voir CALIB_FACTEUR) : ×0,5 sous 4 nT/min, ×1 au-dessus de 10."""
    if dbdt <= CALIB_BAS:
        return dbdt * CALIB_FACTEUR
    if dbdt >= CALIB_HAUT:
        return dbdt
    x = math.log10(dbdt / CALIB_BAS) / math.log10(CALIB_HAUT / CALIB_BAS)   # 0 à 4 nT/min, 1 à 10 nT/min
    return dbdt * CALIB_FACTEUR ** (1 - x)


def analyse_l1(mag, vent):
    m = minutes_actives(mag, ["by_gsm", "bz_gsm"])
    w = minutes_actives(vent, ["proton_speed", "proton_density"])
    communes = sorted(set(m) & set(w))
    if not communes:
        raise ValueError("pas de minute commune champ magnétique / plasma")
    t_fin = communes[-1]
    V = mediane_glissante({t: w[t]["proton_speed"] for t in communes})
    n = mediane_glissante({t: w[t]["proton_density"] for t in communes})
    by = {t: m[t]["by_gsm"] for t in communes}
    bz = {t: m[t]["bz_gsm"] for t in communes}
    P = {t: 2e-6 * n[t] * V[t] ** 2 for t in communes}                    # pression dynamique (nPa)
    phi = {t: newell(V[t], by[t], bz[t]) for t in communes}

    # Prédicteurs du rapport, calculés sur des moyennes de 5 min (comme OMNI)
    P5, phi5 = blocs_5min(P), blocs_5min(phi)
    # Les sauts se mesurent sans les BORD_MIN dernières minutes. En bout de série, la médiane glissante ne voit
    # que le passé et laisse passer une pointe de 2 minutes ; or ces minutes sont encore provisoires. Le 29/11/2026
    # à 09 h 40 UTC, elles portaient une pression de 1,4 nPa au lieu de 0,4, corrigée par la NOAA 5 minutes plus
    # tard : l'outil a annoncé un choc qui n'existait pas. Coût : un vrai saut est vu 2 minutes plus tard.
    stables = [t for t in communes if t <= t_fin - timedelta(minutes=BORD_MIN)]
    sqP5 = {t: math.sqrt(p) for t, p in blocs_5min({t: P[t] for t in stables}).items()}
    V5 = blocs_5min({t: V[t] for t in stables})
    B5 = blocs_5min({t: m[t].get("bt") or math.hypot(m[t].get("bx_gsm") or 0.0, by[t], bz[t]) for t in stables})
    fen2h = [v for t, v in phi5.items() if t > t_fin - timedelta(hours=2)]
    fen1h = [v for t, v in sqP5.items() if t > t_fin - timedelta(hours=1)]
    sauts = []                                                              # saut de sqrt(P) sur ~10 min
    for t, v in sqP5.items():
        if t <= t_fin - timedelta(hours=1):
            continue
        # valeur de référence : le bloc le plus récent situé 5 à 20 min avant (tolère les trous de données)
        avant = [tb for tb in sqP5 if t - timedelta(minutes=20) <= tb <= t - timedelta(minutes=5)]
        if avant:
            ref = avant[-1]
            dV = V5[t] - V5[ref] if t in V5 and ref in V5 else 0.0
            # champ : plus fort du bloc et du suivant / plus faible des 20 min d'avant (les deux instruments ne
            # tombent pas toujours dans le même bloc de 5 min)
            B_avant = [B5[tb] for tb in B5 if t - timedelta(minutes=20) <= tb <= t - timedelta(minutes=5)]
            B_apres = [B5[tb] for tb in (t, t + timedelta(minutes=5)) if tb in B5]
            rB = max(B_apres) / min(B_avant) if B_avant and B_apres and min(B_avant) > 0 else 0.0
            sauts.append((v - sqP5[ref], t, dV, rB))
    saut, t_saut, saut_V, saut_B = max(sauts) if sauts else (0.0, None, 0.0, 0.0)
    phi_moy = max(100.0, moyenne(fen2h))
    hors_domaine = phi_moy > MAX_NEWELL or saut > MAX_SAUT or moyenne(fen1h) > MAX_RACINE_P
    mu = (COEF_L1[0] + COEF_L1[1] * math.log10(min(phi_moy, MAX_NEWELL)) + COEF_L1[2] * min(max(0.0, saut), MAX_SAUT)
          + COEF_L1[3] * min(moyenne(fen1h), MAX_RACINE_P))

    # Délai L1 -> Terre (1,4 million de km jusqu'au choc d'étrave), vitesse moyenne des 30 dernières minutes
    V30 = moyenne([v for t, v in V.items() if t > t_fin - timedelta(minutes=30)])
    delai = min(60.0, max(15.0, 1.4e6 / V30 / 60))
    choc = None
    if saut >= SEUIL_CHOC and saut_V >= SEUIL_CHOC_V and saut_B >= SEUIL_CHOC_B:
        choc = {"vu_a_L1": iso(t_saut), "arrivee_estimee": iso(t_saut + timedelta(minutes=delai)),
                "saut_racine_P": arrondi(saut), "saut_V": arrondi(saut_V, 0),
                "rapport_B": arrondi(saut_B, 2)}

    derniere = m[t_fin]
    serie = [{"t": iso(t), "V": arrondi(V[t], 0), "n": arrondi(n[t], 1), "Bz": arrondi(bz[t], 1),
              "P": arrondi(P[t], 2)} for t in communes if t > t_fin - timedelta(hours=6)]
    return {
        "source": derniere.get("source"), "derniere_mesure": iso(t_fin),
        "V": arrondi(V30, 0), "n": arrondi(moyenne([n[t] for t in communes[-30:]]), 1),
        "Bz": arrondi(bz[t_fin], 1), "By": arrondi(by[t_fin], 1), "P": arrondi(P[t_fin], 2),
        "newell_2h": arrondi(phi_moy, 0), "delai_min": round(delai),
        "arrivee": iso(t_fin + timedelta(minutes=delai)), "choc": choc,
        "dbdt_med": arrondi(calibrer(10 ** mu), 1),
        "dbdt_p90": arrondi(calibrer(10 ** mu) * 10 ** (Z90 * SIGMA_L1), 1),
        "dbdt_med_brut": arrondi(10 ** mu, 1),                              # avant calibrage, pour la traçabilité
        "hors_domaine": hors_domaine,                                       # entrées bornées au domaine d'ajustement
        "serie": serie[::5],                                                # une valeur toutes les 5 min
        "fedome": lecture_fedome_sure(m, w, V, n, communes, t_fin),         # étape 2 (aperçu), voir plus haut
    }


# ---------------------------------------------------------------- 1 bis. lecture « FEDOME » du vent solaire
# Ajouts de l'étape 2 (demandes de L. Birée) : champs nouveaux, aucun champ existant n'est modifié.
# Les seuils viennent de l'analyse hors ligne d'OMNI (1995-2026) et des catalogues de chocs et de CME.
CHOC_DV, CHOC_RN, CHOC_RB, CHOC_RT = 20.0, 1.2, 1.2, 1 / 1.2   # seuils des bases de chocs (ipshocks)
# Niveau G prévu par V·Bs : maximum des moyennes horaires sur les 3 dernières heures (mV/m), seuils ajustés sur
# 1995-2010 pour G1 à G5. Fiabilité mesurée sur 2011-2026 (45 865 fenêtres de 3 h) : quand ce niveau est annoncé,
# part des cas où un orage (G1 ou plus) a eu lieu, et part des cas où le niveau observé est à un cran près.
SEUILS_VBS = [2.75, 4.0, 6.25, 10.75, 25.0]
FIABILITE_G = {0: {"cas": 44113, "orage": 2, "a_un_niveau": 100},
               1: {"cas": 1154, "orage": 34, "a_un_niveau": 100},
               2: {"cas": 430, "orage": 72, "a_un_niveau": 71},
               3: {"cas": 123, "orage": 96, "a_un_niveau": 78},
               4: {"cas": 43, "orage": 100, "a_un_niveau": 84},
               5: {"cas": 2, "orage": None, "a_un_niveau": None}}     # 2 cas : pas de statistique possible


def lecture_fedome(m, w, V, n, communes, t_fin):
    """Lecture du vent solaire dans l'ordre physique des signatures (note FEDOME) :
      1. choc : la vitesse saute (cause), puis le plasma et le champ se compriment, puis le plasma chauffe
         (conséquences). P = n·V² n'est pas un critère : c'est une conséquence de n et de V ;
      2. type de structure : CME (plasma anormalement froid) ou vent rapide de trou coronal ;
      3. orientation du champ : angles θB, φB et angle d'horloge ;
      4. niveau G prévu par V·Bs, avec sa fiabilité.
    Rejoué sur 2024 (OMNI 5 min, 77 chocs du catalogue DONKI) : 44 % des chocs vus contre 25 % pour le
    détecteur actuel, même part de fausses alertes (environ 1 sur 4)."""
    stables = [t for t in communes if t <= t_fin - timedelta(minutes=BORD_MIN)]
    T = {t: w[t].get("proton_temperature") for t in stables}
    Bt = {t: m[t].get("bt") or math.hypot(m[t].get("bx_gsm") or 0.0, m[t]["by_gsm"], m[t]["bz_gsm"]) for t in stables}
    V5, n5, B5 = (blocs_5min({t: x[t] for t in stables}) for x in (V, n, Bt))
    T5 = blocs_5min({t: v for t, v in T.items() if v})

    # 1. Choc : plateau avant (blocs de t-20 à t-5 min) contre plateau après (blocs t et t+5 min)
    def plateau(serie, t, de, a):
        v = [x for tb, x in serie.items() if t + timedelta(minutes=de) <= tb <= t + timedelta(minutes=a)]
        return sum(v) / len(v) if v else None

    meilleur = None
    for t in V5:
        if t <= t_fin - timedelta(hours=1) or t + timedelta(minutes=10) > t_fin:   # le bloc t+5 doit être complet
            continue
        av = {k: plateau(x, t, -20, -5) for k, x in (("V", V5), ("n", n5), ("B", B5), ("T", T5))}
        ap = {k: plateau(x, t, 0, 5) for k, x in (("V", V5), ("n", n5), ("B", B5), ("T", T5))}
        if av["V"] is None or ap["V"] is None:
            continue
        r = lambda k: ap[k] / av[k] if av[k] and ap[k] else None
        etapes = {"vitesse": ap["V"] - av["V"] >= CHOC_DV,
                  "compression": bool(r("n") and r("B") and r("n") >= CHOC_RN and r("B") >= CHOC_RB),
                  "chauffage": r("T") is None or r("T") >= CHOC_RT}          # sans température, étape non testée
        cand = {"t": t, "dV": ap["V"] - av["V"], "rn": r("n"), "rB": r("B"), "rT": r("T"), "etapes": etapes}
        if meilleur is None or cand["dV"] > meilleur["dV"]:
            meilleur = cand
    V30 = moyenne([v for t, v in V.items() if t > t_fin - timedelta(minutes=30)])
    delai = min(60.0, max(15.0, 1.4e6 / V30 / 60))
    choc = None
    if meilleur:
        e = meilleur["etapes"]
        choc = {"detecte": e["vitesse"] and e["compression"] and e["chauffage"],
                "etapes": e, "instant_L1": iso(meilleur["t"]),
                "arrivee_estimee": iso(meilleur["t"] + timedelta(minutes=delai)),
                "saut_V": arrondi(meilleur["dV"], 0), "rapport_n": arrondi(meilleur["rn"], 2),
                "rapport_B": arrondi(meilleur["rB"], 2), "rapport_T": arrondi(meilleur["rT"], 2)}

    # 2. Type de structure, sur la dernière heure. T_calc = 640·V - 1,5e5 (note FEDOME) ; dans une CME, le plasma
    #    est bien plus froid. Vérifié sur 258 000 heures (1996-2026) : en vent rapide (V > 550 km/s), T < 0,4·T_calc
    #    sépare CME et trou coronal (HSS 0,66) ; « T < T_calc » tel quel ne sépare rien (HSS 0,04). Sous 550 km/s,
    #    T_calc n'a plus de sens (négatif sous 234 km/s) : on prend le critère de Richardson et Cane
    #    (T < 0,5·T attendue, formule de Lopez 1987).
    #    Sans signature, on ne conclut pas « trou coronal » : une CME complexe et chaude (mai 2024) passe aussi le
    #    test à côté ; le critère voit 66 % des heures de CME en vent rapide, 54 % sur tout le vent (Richardson-Cane).
    h1 = [t for t in stables if t > t_fin - timedelta(hours=1) and T.get(t)]
    structure = None
    if len(h1) >= 20:
        v_, n_, T_, B_ = (moyenne([x[t] for t in h1]) for x in (V, n, T, Bt))
        beta = (T_ * 4.16e-5 + 5.34) * n_ / B_ ** 2 if B_ else None        # bêta du plasma, formule d'OMNI
        if v_ > 550:
            t_ref, seuil, nom = 640 * v_ - 1.5e5, 0.4, "T_calc FEDOME"
            verdict = "cme" if T_ < seuil * t_ref else "rapide_sans_signature"
        else:
            t_ref = ((0.031 * v_ - 5.1) ** 2 * 1e3) if v_ < 500 else (0.51 * v_ - 142) * 1e3
            seuil, nom = 0.5, "T attendue (Lopez)"
            verdict = "cme" if T_ < seuil * t_ref else "lent_sans_signature"
        structure = {"type": verdict, "V": arrondi(v_, 0), "T": arrondi(T_, -3), "T_ref": arrondi(t_ref, -3),
                     "rapport_T": arrondi(T_ / t_ref, 2), "seuil": seuil, "reference": nom, "beta": arrondi(beta, 2)}

    # 3. Angles du champ sur les 30 dernières minutes (moyenne des composantes GSM)
    m30 = [t for t in communes if t > t_fin - timedelta(minutes=30)]
    bx = moyenne([m[t].get("bx_gsm") for t in m30])
    by = moyenne([m[t]["by_gsm"] for t in m30])
    bz = moyenne([m[t]["bz_gsm"] for t in m30])
    angles = None
    if bx is not None and by is not None and bz is not None:
        b = math.sqrt(bx * bx + by * by + bz * bz)
        angles = {"theta_B": arrondi(math.degrees(math.asin(bz / b)), 0) if b else None,     # -90 sud, +90 nord
                  "phi_B": arrondi(math.degrees(math.atan2(by, bx)), 0),                  # -180 à 180
                  "horloge": arrondi(math.degrees(math.atan2(by, bz)) % 360, 0)}           # 0 nord, 180 sud

    # 4. Niveau G prévu pour les 3 prochaines heures : V·Bs (mV/m), Bs = composante sud du champ
    vbs = {t: V[t] * max(0.0, -m[t]["bz_gsm"]) / 1000 for t in communes}
    heures = [moyenne([x for t, x in vbs.items() if t_fin - timedelta(hours=k + 1) < t <= t_fin - timedelta(hours=k)])
              for k in range(3)]
    heures = [h for h in heures if h is not None]
    g = None
    if heures:
        es = max(heures)
        niveau = sum(es >= s_ for s_ in SEUILS_VBS)
        g = {"niveau": niveau, "VBs": arrondi(es, 2), "fiabilite": FIABILITE_G[niveau]}
    return {"choc": choc, "structure": structure, "angles": angles, "g_prevu": g}


def lecture_fedome_sure(*args):
    """Champ ajouté pour l'aperçu : une erreur ici ne doit jamais casser l'analyse L1 dont dépend le site."""
    try:
        return lecture_fedome(*args)
    except Exception as e:                                              # noqa: BLE001 (volontairement large)
        return {"erreur": str(e)[:200]}


# ---------------------------------------------------------------- 2. Kp observé et prévu
def dbdt_kp(kp, sigma_kp):
    """Modèle Kp du rapport : dB/dt médian et P90 (nT/min). sigma_kp = incertitude sur le Kp lui-même."""
    mu = KP_A + KP_B * kp
    s = math.sqrt(KP_SIGMA ** 2 + (KP_B * sigma_kp) ** 2)
    return arrondi(10 ** mu, 1), arrondi(10 ** (mu + Z90 * s), 1)


def analyse_kp(donnees, maintenant):
    lignes = []
    for e in donnees:
        if isinstance(e, dict):
            t, kp, statut = e.get("time_tag"), e.get("kp"), e.get("observed")
        else:                                                               # ancien format : listes
            if e[0] == "time_tag":
                continue
            t, kp, statut = e[0], e[1], e[2]
        if t is None or kp is None:
            continue
        lignes.append({"t": date(t), "kp": float(kp), "statut": statut})
    obs = [l for l in lignes if l["statut"] in ("observed", "estimated") and l["t"] <= maintenant]
    futur = [l for l in lignes if l["t"] + timedelta(hours=3) > maintenant]

    def pic(heures):
        f = [l for l in futur if l["t"] < maintenant + timedelta(hours=heures)]
        if not f:
            return None
        l = max(f, key=lambda x: x["kp"])
        med, p90 = dbdt_kp(l["kp"], 0.0 if l["statut"] == "observed" else SIGMA_KP_PREVU)
        return {"t": iso(l["t"]), "kp": l["kp"], "statut": l["statut"], "dbdt_med": med, "dbdt_p90": p90}

    dernier = obs[-1] if obs else None
    return {
        "observe": {"t": iso(dernier["t"]), "kp": dernier["kp"]} if dernier else None,
        "pic_24h": pic(24), "pic_72h": pic(72),
        "serie": [{"t": iso(l["t"]), "kp": l["kp"], "statut": l["statut"]}
                  for l in lignes if l["t"] > maintenant - timedelta(hours=24)],
    }


# ---------------------------------------------------------------- 2 bis. CME en route (coronographes, WSA-ENLIL)
def fiche_cme(s, t, maintenant):
    """Ce que la page affiche pour une simulation WSA-ENLIL qui prévoit un impact sur Terre à l'instant t."""
    # clés en texte ("90", "135", "180") : identiques en Python et dans le JSON lu par la page et par alertes.py
    kp = {str(a): s.get(f"kp_{a}") for a in (90, 135, 180)}
    dbdt = {a: dbdt_kp(k, SIGMA_KP_PREVU) for a, k in kp.items() if k is not None}
    return {
        "arrivee": iso(t), "dans_h": arrondi((t - maintenant).total_seconds() / 3600, 1),
        "erreur_h": CME_ERREUR_H, "effleurement": bool(s.get("isEarthGB")),
        "impact_mineur": bool(s.get("isEarthMinorImpact")),
        "kp": kp, "dbdt_med": {a: v[0] for a, v in dbdt.items()}, "dbdt_p90": {a: v[1] for a, v in dbdt.items()},
        "magnetopause_re": s.get("rmin_re"), "duree_h": s.get("estimatedDuration"),
        "cmes": [{"id": c.get("CMEID"), "depart": c.get("cmeStartTime"), "vitesse": c.get("speed"),
                  "demi_angle": c.get("halfAngle")} for c in s.get("cmeInputs") or []],
        "simulation": s.get("simulationID"), "calculee": s.get("modelCompletionTime"), "lien": s.get("link"),
    }


def analyse_cme(simulations, maintenant):
    """CME attendues sur Terre d'après la dernière simulation WSA-ENLIL de chacune.

    Une même CME est simulée plusieurs fois (mesures affinées, ou nouvelle CME ajoutée au calcul) : on parcourt
    les simulations de la plus récente à la plus ancienne et on ne garde une simulation que si aucune de ses CME
    n'apparaît dans une simulation plus récente. Si la plus récente ne prévoit plus d'impact, la CME disparaît.
    Kp estimé par ENLIL pour un angle d'horloge du champ de 90° (Bz nul), 135° et 180° (Bz plein sud) : l'orientation
    réelle ne se mesure qu'à L1, d'où la fourchette.
    """
    vues, attendues, anonymes = set(), [], []
    for s in sorted(simulations, key=lambda x: x.get("modelCompletionTime") or "", reverse=True):
        ids = {c.get("CMEID") for c in s.get("cmeInputs") or [] if c.get("CMEID")}
        arrivee = s.get("estimatedShockArrivalTime")
        if not ids:
            # Simulation toute récente, pas encore rattachée à une CME du catalogue (DONKI le fait plus tard) :
            # traitée plus bas.
            if arrivee:
                anonymes.append(s)
            continue
        if ids & vues:
            vues |= ids
            continue
        vues |= ids
        if not arrivee:
            continue
        t = date(arrivee)
        if t >= maintenant - timedelta(hours=24):                          # arrivée passée depuis plus d'un jour : non
            attendues.append(fiche_cme(s, t, maintenant))
    # Simulations anonymes (de la plus récente à la plus ancienne). On les écarte :
    #  - au bout de 12 h : DONKI publie entre-temps des simulations rattachées à la CME ;
    #  - dès qu'une simulation plus récente, rattachée et qui touche la Terre, porte sur une CME déjà partie au moment
    #    du calcul anonyme : c'est très probablement la même CME, mieux mesurée (cas du 6 octobre 2026 : deux calculs
    #    anonymes à 12 h, Kp 4 à 7, remplacés à 17 h par la CME de 9 h 53 à 424 km/s, Kp 3 à 4) ;
    #  - si l'arrivée tombe à moins de 12 h d'une CME déjà retenue (même CME simulée plusieurs fois).
    rattachees = [s for s in simulations if s.get("estimatedShockArrivalTime") and s.get("cmeInputs")]
    for s in anonymes:
        t, calcul = date(s["estimatedShockArrivalTime"]), date(s["modelCompletionTime"])
        if t < maintenant - timedelta(hours=24) or maintenant - calcul > timedelta(hours=12):
            continue
        if any(date(r["modelCompletionTime"]) > calcul and
               any(c.get("cmeStartTime") and date(c["cmeStartTime"]) <= calcul for c in r["cmeInputs"])
               for r in rattachees):
            continue
        if any(abs((t - date(a["arrivee"])).total_seconds()) < 12 * 3600 for a in attendues):
            continue
        attendues.append(fiche_cme(s, t, maintenant))
    return {"attendues": sorted(attendues, key=lambda x: x["arrivee"]), "n_simulations": len(simulations)}


def lire_donki(maintenant, erreurs):
    """Simulations des 7 derniers jours, avec un cache de 30 min (fichier docs/donki.json)."""
    cache = SORTIE / "donki.json"
    if cache.exists():
        c = json.loads(cache.read_text())
        if maintenant - date(c["lu"]) < timedelta(minutes=CME_CACHE_MIN):
            return c["simulations"]
    try:
        url = URL_CME.format(debut=(maintenant - timedelta(days=7)).strftime("%Y-%m-%d"),
                             fin=maintenant.strftime("%Y-%m-%d"))
        texte = lire_url(url)
        sims = json.loads(texte) if texte.strip() else []                  # réponse vide = aucune simulation
    except Exception as e:
        erreurs.append(f"cme : {e}")
        return json.loads(cache.read_text())["simulations"] if cache.exists() else None
    cache.write_text(json.dumps({"lu": iso(maintenant), "simulations": sims}, separators=(",", ":")))
    return sims


# ---------------------------------------------------------------- 3. Chambon-la-Forêt
def lire_iaga(texte):
    """Format IAGA-2002 : DATE TIME DOY X Y Z G. Les minutes manquantes valent 99999."""
    mesures = {}
    for ligne in texte.splitlines():
        p = ligne.split()
        if len(p) >= 6 and len(p[0]) == 10 and p[0][4] == "-" and p[0][7] == "-":
            try:
                X, Y = float(p[3]), float(p[4])
            except ValueError:
                continue
            if abs(X) < 88888 and abs(Y) < 88888:
                mesures[date(p[0] + "T" + p[1])] = (X, Y)
    return mesures


def analyse_clf(mesures, maintenant):
    if len(mesures) < 2:
        raise ValueError("pas de données récentes à Chambon")
    temps = sorted(mesures)
    h = {}                                                                  # dB/dt horizontal (nT/min)
    for a, b in zip(temps[:-1], temps[1:]):
        if b - a == timedelta(minutes=1):
            dX, dY = mesures[b][0] - mesures[a][0], mesures[b][1] - mesures[a][1]
            h[b] = (math.hypot(dX, dY), dX, dY)
    t_fin = temps[-1]
    recents = {t: v for t, v in h.items() if t > t_fin - timedelta(hours=1)}
    t_max = max(recents, key=lambda t: recents[t][0]) if recents else None
    theta, periode = None, None
    if t_max is not None:
        hmax, dX, dY = recents[t_max]
        theta = math.degrees(math.atan2(dY, dX)) % 180                       # 0° = variation nord-sud
        if hmax >= 5:                                                       # période de Rice sur l'heure
            fen = [t for t in temps if t > t_fin - timedelta(hours=1)]
            c, s = math.cos(math.radians(theta)), math.sin(math.radians(theta))
            b = [mesures[t][0] * c + mesures[t][1] * s for t in fen]
            k = list(range(len(b)))
            km, bm = moyenne(k), moyenne(b)
            pente = sum((x - km) * (y - bm) for x, y in zip(k, b)) / max(1e-9, sum((x - km) ** 2 for x in k))
            r = [y - bm - pente * (x - km) for x, y in zip(k, b)]
            d = [r2 - r1 for r1, r2 in zip(r[:-1], r[1:])]
            vb, vd = moyenne([x * x for x in r]), moyenne([x * x for x in d])
            if vd and vd > 0:
                periode = 2 * math.pi * math.sqrt(vb / vd)
    return {
        "derniere_mesure": iso(t_fin), "retard_min": round((maintenant - t_fin).total_seconds() / 60),
        "dbdt_max_1h": arrondi(recents[t_max][0], 1) if t_max else None, "heure_max": iso(t_max),
        "theta": arrondi(theta, 0), "periode_min": arrondi(periode, 1),
        "serie": [{"t": iso(t), "h": arrondi(v[0], 1)} for t, v in sorted(h.items())
                  if t > t_fin - timedelta(hours=6)],
        "_h": {t: v[0] for t, v in h.items()},                              # usage interne (historique)
    }


def constat_de_secours(clf, maintenant, debut, erreurs):
    """Chambon absent ou en retard : constat sur l'observatoire de SECOURS_CLF le plus à jour (le premier à moins
    d'une heure de retard, sinon le moins en retard). Renvoie None si aucun ne fait mieux que Chambon."""
    meilleur = None
    for o in SECOURS_CLF:
        try:
            texte = lire_url(URL_CLF.format(debut=debut).replace("observatoryIagaCode=CLF", f"observatoryIagaCode={o}"))
            r = analyse_clf(lire_iaga(texte), maintenant)
        except Exception:
            continue
        r["observatoire"] = o
        if meilleur is None or r["retard_min"] < meilleur["retard_min"]:
            meilleur = r
        if r["retard_min"] <= SECOURS_APRES_MIN:
            break
    if meilleur is None or (clf and clf["retard_min"] <= meilleur["retard_min"]):
        return None
    meilleur["remplace"] = {"observatoire": "CLF", "derniere_mesure": clf["derniere_mesure"] if clf else None}
    erreurs.append(f"Chambon indisponible : constat de secours à {NOMS_OBS[meilleur['observatoire']]}")
    return meilleur


# ---------------------------------------------------------------- 3 bis. seconde couche (en observation)
# La prévision L1 ne sait pas ce que Chambon mesure déjà. Par temps calme, la dernière heure mesurée en dit
# beaucoup sur la suivante. Régression ajustée sur les heures du 6/10 au 15/11/2026, vérifiée sur celles du 16/11
# au 8/12 (543 h jamais vues) : corrélation 0,47 -> 0,56, erreur type ×1,55 -> ×1,52, P90 tenu 95 % -> 97 %.
#     log10(corrigé) = 0,056 + 0,303·log10(prévu L1) + 0,565·log10(max dB/dt de la dernière heure à Chambon)
# Garde-fous : la mesure suit l'orage avec une heure de retard et raterait son début. Donc on ne corrige la médiane
# que sous 10 nT/min prévus, et le P90 corrigé n'est jamais plus bas que celui du modèle : une alerte ne peut
# jamais être affaiblie. En observation : calculé et validé à part, rien d'affiché ne change.
COUCHE2 = (0.056, 0.303, 0.565)
COUCHE2_SIGMA = 0.186                  # écart type des résidus (dex)
COUCHE2_MAX = 10.0                     # nT/min : au-delà, la médiane du modèle est gardée telle quelle


def seconde_couche(l1, clf):
    """Prévision corrigée par la dernière heure mesurée à Chambon, ou None si cette mesure manque."""
    if not l1 or not clf or clf.get("observatoire", "CLF") != "CLF" or (clf.get("retard_min") or 99) > 30:
        return None
    prevu, mesure = l1.get("dbdt_med"), clf.get("dbdt_max_1h")
    if not prevu or not mesure or prevu <= 0 or mesure <= 0:
        return None
    a, b, c = COUCHE2
    corrige = 10 ** (a + b * math.log10(prevu) + c * math.log10(mesure))
    med = corrige if prevu < COUCHE2_MAX else prevu
    p90 = max(l1["dbdt_p90"], corrige * 10 ** (Z90 * COUCHE2_SIGMA)) if prevu < COUCHE2_MAX else l1["dbdt_p90"]
    return {"dbdt_med": arrondi(med, 1), "dbdt_p90": arrondi(p90, 1), "derniere_heure": mesure}


# ---------------------------------------------------------------- 4. auto-validation
def mettre_a_jour_historique(hist, maintenant, l1, clf_h):
    """Une ligne par heure : prévision émise au début de l'heure, puis dB/dt maximal mesuré pendant l'heure."""
    heure = maintenant.replace(minute=0, second=0, microsecond=0)
    cle = iso(heure)
    # GitHub retarde souvent ses lancements de 10 à 20 min : on accepte la première collecte
    # des 30 premières minutes de l'heure, et on note avec quel retard la prévision a été émise.
    if l1 and cle not in hist and maintenant - heure < timedelta(minutes=30):
        hist[cle] = {"prevu_med": l1["dbdt_med"], "prevu_p90": l1["dbdt_p90"],
                     "prevu_med_brut": l1.get("dbdt_med_brut"), "observe": None,
                     "emise_min": int((maintenant - heure).total_seconds() // 60)}
        if l1.get("couche2"):                                               # seconde couche, en observation
            hist[cle]["prevu_med_2c"] = l1["couche2"]["dbdt_med"]
            hist[cle]["prevu_p90_2c"] = l1["couche2"]["dbdt_p90"]
    for k, ligne in hist.items():
        debut = date(k)
        if ligne["observe"] is None and clf_h and debut + timedelta(hours=1) <= maintenant:
            valeurs = [v for t, v in clf_h.items() if debut <= t < debut + timedelta(hours=1)]
            if len(valeurs) >= 54:                                          # au moins 90 % de l'heure
                ligne["observe"] = round(max(valeurs), 1)
    return dict(sorted(hist.items()))                                       # tout est gardé : c'est le jeu de validation


# ---------------------------------------------------------------- 5. Journal (archives)
def ajouter_csv(fichier, entete, lignes):
    """Ajoute des lignes à un CSV (crée le fichier et son en-tête si besoin)."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    neuf = not fichier.exists()
    with fichier.open("a", encoding="utf-8") as f:
        if neuf:
            f.write(",".join(entete) + "\n")
        for l in lignes:
            f.write(",".join("" if x is None else str(x) for x in l) + "\n")


def archiver_l1(mag, vent):
    """Garde les mesures brutes à la minute du satellite actif, un fichier par jour.
    La NOAA n'en garde que quelques jours en ligne, et OMNI (utilisé dans le rapport) est une série
    retraitée : ces données temps réel, avec leur bruit, sont celles qu'il faut pour juger l'outil."""
    m = minutes_actives(mag, ["bz_gsm"])
    w = minutes_actives(vent, ["proton_speed"])
    toutes = sorted(set(m) | set(w))
    if not toutes:
        return
    stables = [t for t in toutes if t <= toutes[-1] - timedelta(minutes=10)]  # les dernières minutes peuvent encore
    par_jour = {}                                                           # changer de satellite : on attend 10 min
    for t in stables:
        par_jour.setdefault(t.strftime("%Y-%m-%d"), []).append(t)
    for jour, minutes in par_jour.items():
        fichier = JOURNAL / "l1" / f"l1_{jour}.csv"
        deja = {l.split(",")[0] for l in fichier.read_text().splitlines()[1:]} if fichier.exists() else set()
        lignes = []
        for t in minutes:
            if iso(t) in deja:
                continue
            a, b = m.get(t, {}), w.get(t, {})
            lignes.append([iso(t), a.get("source") or b.get("source"), b.get("proton_speed"), b.get("proton_density"),
                           b.get("proton_temperature"), a.get("bt"), a.get("bx_gsm"), a.get("by_gsm"), a.get("bz_gsm")])
        if lignes:
            ajouter_csv(fichier, ["t", "source", "V", "n", "T", "Bt", "Bx_gsm", "By_gsm", "Bz_gsm"], lignes)


def archiver_cme(simulations):
    """Chaque simulation WSA-ENLIL qui prévoit un impact sur Terre, une seule fois. Comparée plus tard aux chocs
    détectés à L1 (journal des collectes), elle donne l'erreur réelle sur l'heure d'arrivée."""
    fichier = JOURNAL / "cme_previsions.csv"
    deja = {l.split(",")[0] for l in fichier.read_text().splitlines()[1:]} if fichier.exists() else set()
    lignes = []
    for s in sorted(simulations, key=lambda x: x.get("modelCompletionTime") or ""):
        if not s.get("estimatedShockArrivalTime") or s.get("simulationID") in deja:
            continue
        cmes = s.get("cmeInputs") or []
        lignes.append([s["simulationID"], s.get("modelCompletionTime"), s["estimatedShockArrivalTime"],
                       " ".join(c.get("CMEID", "") for c in cmes), max((c.get("speed") or 0) for c in cmes) if cmes else "",
                       s.get("isEarthGB"), s.get("isEarthMinorImpact"), s.get("kp_90"), s.get("kp_135"), s.get("kp_180"),
                       s.get("rmin_re"), s.get("estimatedDuration")])
    if lignes:
        ajouter_csv(fichier, ["simulation", "calculee", "arrivee_prevue", "cme", "vitesse_max", "effleurement",
                              "impact_mineur", "kp_90", "kp_135", "kp_180", "magnetopause_re", "duree_h"], lignes)


def journaliser(etat, maintenant):
    """Une ligne par collecte : ce que l'outil disait à cet instant (un fichier par mois)."""
    l1, kp, clf = etat["l1"] or {}, etat["kp"] or {}, etat["clf"] or {}
    pic, obs, choc = kp.get("pic_24h") or {}, kp.get("observe") or {}, l1.get("choc") or {}
    ajouter_csv(JOURNAL / f"collectes_{maintenant:%Y-%m}.csv",
                ["t", "l1_source", "l1_derniere", "V", "n", "Bz", "By", "P", "newell_2h", "delai_min",
                 "choc_vu_a_L1", "choc_arrivee", "dbdt_med", "dbdt_p90", "kp_observe", "kp_pic24", "kp_pic24_p90",
                 "clf_max_1h", "clf_heure_max", "clf_retard_min", "clf_theta", "clf_periode_min", "alerte", "erreurs"],
                [[iso(maintenant), l1.get("source"), l1.get("derniere_mesure"), l1.get("V"), l1.get("n"), l1.get("Bz"),
                  l1.get("By"), l1.get("P"), l1.get("newell_2h"), l1.get("delai_min"), choc.get("vu_a_L1"),
                  choc.get("arrivee_estimee"), l1.get("dbdt_med"), l1.get("dbdt_p90"), obs.get("kp"), pic.get("kp"),
                  pic.get("dbdt_p90"), clf.get("dbdt_max_1h"), clf.get("heure_max"), clf.get("retard_min"),
                  clf.get("theta"), clf.get("periode_min"), (etat.get("alerte") or {}).get("niveau"),
                  len(etat.get("erreurs") or [])]])


# ---------------------------------------------------------------- programme principal
def main():
    demo = "--demo" in sys.argv
    SORTIE.mkdir(exist_ok=True)
    if demo:
        d = ICI / "demo"
        maintenant = datetime(2024, 5, 10, 16, 35, tzinfo=timezone.utc)
        sources = {"mag": json.loads((d / "rtsw_mag_1m.json").read_text()),
                   "vent": json.loads((d / "rtsw_wind_1m.json").read_text()),
                   "kp": json.loads((d / "kp.json").read_text()),
                   "clf": (d / "clf.iaga").read_text()}
    else:
        maintenant = datetime.now(timezone.utc)
        debut = (maintenant - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:00Z")  # le serveur BGS refuse les secondes
        sources, erreurs_lecture = {}, []
        for cle, url, est_json in (("mag", URL_MAG, True), ("vent", URL_VENT, True), ("kp", URL_KP, True),
                                    ("clf", URL_CLF.format(debut=debut), False)):
            try:
                texte = lire_url(url)
                sources[cle] = json.loads(texte) if est_json else texte
            except Exception as e:                                          # une source en panne ne bloque pas les autres
                erreurs_lecture.append(f"{cle} : {e}")

    erreurs = [] if demo else erreurs_lecture
    etat = {"genere": iso(maintenant), "demo": demo, "l1": None, "kp": None, "clf": None, "cme": None, "sol": None,
            "hpo": None}
    for cle, besoins, fonction in (("l1", ("mag", "vent"), lambda: analyse_l1(sources["mag"], sources["vent"])),
                                   ("kp", ("kp",), lambda: analyse_kp(sources["kp"], maintenant)),
                                   ("clf", ("clf",), lambda: analyse_clf(lire_iaga(sources["clf"]), maintenant))):
        if any(k not in sources for k in besoins):                          # source illisible : déjà signalée
            continue
        try:
            etat[cle] = fonction()
        except Exception as e:
            erreurs.append(f"{cle} : {e}")
    if etat["clf"]:
        etat["clf"]["observatoire"] = "CLF"
    if not demo and (not etat["clf"] or etat["clf"]["retard_min"] > SECOURS_APRES_MIN):
        etat["clf"] = constat_de_secours(etat["clf"], maintenant, debut, erreurs) or etat["clf"]
    clf_h = etat["clf"].pop("_h") if etat["clf"] else None
    if etat["clf"] and etat["clf"]["observatoire"] != "CLF":
        clf_h = None                                                    # pas de validation sur un autre observatoire
    simulations = None if demo else lire_donki(maintenant, erreurs)       # pas de CME dans la démonstration
    if simulations is not None:
        try:
            etat["cme"] = analyse_cme(simulations, maintenant)
        except Exception as e:
            erreurs.append(f"cme : {e}")

    if demo:                                                            # calculé une fois (avant le choc : calme)
        etat["sol"] = json.loads((ICI / "demo" / "sol.json").read_text())
    else:                                                               # courant induit d'après 6 magnétomètres
        try:
            avant = json.loads((SORTIE / "etat_courant.json").read_text()).get("sol")
        except Exception:
            avant = None
        try:
            etat["sol"] = sol.analyse_sol(sources.get("clf"), maintenant, avant, lire_url)
        except Exception as e:
            erreurs.append(f"sol : {e}")
        try:                                                            # ap30 du GFZ : outil de lecture (exploitant)
            avant_hpo = json.loads((SORTIE / "etat_courant.json").read_text()).get("hpo")
        except Exception:
            avant_hpo = None
        try:
            etat["hpo"] = hpo.analyse_hpo(maintenant, avant_hpo, lire_url)
        except Exception as e:
            erreurs.append(f"ap30 : {e}")

    if etat["l1"]:
        try:
            etat["l1"]["couche2"] = seconde_couche(etat["l1"], etat["clf"])
        except Exception as e:                                          # noqa: BLE001 (ne doit rien bloquer)
            erreurs.append(f"seconde couche : {e}")
    fichier_hist = SORTIE / ("historique_demo.json" if demo else "historique.json")
    hist = json.loads(fichier_hist.read_text()) if fichier_hist.exists() else {}
    for ligne in hist.values():                       # heures prévues avant le calibrage (12/10/2026) : on garde la
        if "prevu_med_brut" not in ligne and ligne.get("prevu_med"):    # prévision brute et on lui applique le même
            ligne["prevu_med_brut"] = ligne["prevu_med"]                # calibrage, pour une validation homogène
            ligne["prevu_med"] = arrondi(calibrer(ligne["prevu_med_brut"]), 1)
            ligne["prevu_p90"] = arrondi(calibrer(ligne["prevu_med_brut"]) * 10 ** (Z90 * SIGMA_L1), 1)
            ligne["calibre_apres_coup"] = True
    hist = mettre_a_jour_historique(hist, maintenant, etat["l1"], clf_h)
    fichier_hist.write_text(json.dumps(hist, indent=0))
    etat["historique"] = [{"heure": k, **v} for k, v in list(hist.items())[-48:]]
    etat["validation"] = validation.tout(hist)
    etat["bulletins"] = bulletins.rediger(etat)
    etat["alerte"] = alertes.traiter(etat, maintenant, None if demo else SORTIE / "alertes.json", erreurs,
                                     dossier_cap=None if demo else SORTIE / "cap")
    if not demo:                                                        # sources en panne depuis trop longtemps
        try:
            donki = json.loads((SORTIE / "donki.json").read_text()) if (SORTIE / "donki.json").exists() else None
            etat["sources_en_panne"] = sante.verifier(etat, maintenant, SORTIE / "sources.json", erreurs, donki)
        except Exception as e:
            erreurs.append(f"surveillance des sources : {e}")
    etat["erreurs"] = erreurs

    if not demo:
        try:
            if "mag" in sources and "vent" in sources:
                archiver_l1(sources["mag"], sources["vent"])
            if simulations:
                archiver_cme(simulations)
            journaliser(etat, maintenant)
            so = etat.get("sol") or {}
            if so.get("calcule") == iso(maintenant):                       # nouveau calcul (toutes les 10 min)
                part = so.get("part_mesuree") or {}
                ajouter_csv(JOURNAL / f"sol_{maintenant:%Y-%m}.csv",
                            ["t", "t_fin", "I_max", "lieu_max", "heure_max", *[f"mesure_{o}" for o in part]],
                            [[iso(maintenant), so["t_fin"], so["max"], so.get("lieu_max"), so.get("heure_max"),
                              *part.values()]])
        except Exception as e:                                              # l'archive ne doit jamais bloquer la page
            erreurs.append(f"journal : {e}")

    nom = "etat_demo.json" if demo else "etat_courant.json"
    (SORTIE / nom).write_text(json.dumps(etat, ensure_ascii=False, separators=(",", ":")))
    l1, clf = etat["l1"] or {}, etat["clf"] or {}
    print(f"{nom} écrit à {iso(maintenant)} | L1 {l1.get('source')} {l1.get('derniere_mesure')} "
          f"dB/dt prévu {l1.get('dbdt_med')} (P90 {l1.get('dbdt_p90')}) | Chambon {clf.get('dbdt_max_1h')} nT/min, "
          f"retard {clf.get('retard_min')} min | erreurs : {erreurs or 'aucune'}")


if __name__ == "__main__":
    main()
