# Veille CIG France, version en direct

Cette version de l'outil se nourrit **toute seule** des données du moment :

| Horizon | Source | Ce qu'on en tire |
|---|---|---|
| Veille CME (1 à 3 jours) | CME vues par les coronographes, simulées par WSA-ENLIL (NASA, base DONKI) | Heure d'arrivée du choc (±10 h) et Kp estimé selon l'orientation du champ : la force reste inconnue jusqu'à L1 |
| Veille (24 h) | Kp prévu à 3 jours par la NOAA | dB/dt attendu (modèle Kp du rapport) |
| Pré-alerte (20 à 60 min) | Vent solaire mesuré à L1 par la NOAA (SOLAR-1, DSCOVR, ACE, IMAP), à la minute | dB/dt de l'heure qui commence (modèle vent solaire du rapport), détection des chocs et heure d'arrivée |
| Constat (maintenant) | Magnétomètre de Chambon-la-Forêt, INTERMAGNET (environ 15 min de retard) | dB/dt réellement mesuré, direction et période |

Chaque heure, la prévision est aussi comparée au dB/dt mesuré ensuite : l'outil se valide lui-même au fil des jours.

## Comment ça marche

```
NOAA (L1, Kp) ─┐
               ├─> collecteur.py ──> docs/etat_courant.json ──> docs/cig.html (la page)
Chambon ───────┘     (toutes les 5 min)   docs/historique.json
```

**Pourquoi un collecteur ?** Une page web n'a pas le droit d'aller lire n'importe quel site (sécurité des navigateurs). Le collecteur, lui, est un programme : il va chercher les données, applique les modèles du rapport et écrit un petit fichier JSON. La page lit ce fichier, qui est rangé à côté d'elle, et calcule la carte avec les coefficients du réseau déjà intégrés.

| Fichier | Rôle |
|---|---|
| `collecteur.py` | Lit les trois sources, calcule les dB/dt prévus et mesurés, écrit `docs/etat_courant.json` et `docs/historique.json`. Bibliothèque Python standard uniquement : rien à installer. |
| `docs/index.html` | Page d'accueil du site commun : trois onglets, Soleil, Télécoms et CIG France, chacun affichant sa page dans un cadre. |
| `docs/soleil.html` | La page État du Soleil (autre membre du groupe), images et données lues directement par le navigateur. |
| `docs/cig.html` | La page Veille CIG France complète (tous les modes + le mode Direct). S'ouvre seule ou par `…/#cig`. |
| `docs/telecom.html` | La page Veille SWx Télécoms (autre membre du groupe), données NOAA lues directement par le navigateur. |
| `docs/etat_demo.json` | Une démonstration : le 10 mai 2024 à 16 h 35 UTC, quand le choc est déjà mesuré à L1 mais pas encore arrivé. La page l'affiche si le vrai fichier n'existe pas encore. |
| `demo/` | Les données qui ont servi à fabriquer la démonstration (`python collecteur.py --demo`). |
| `validation.py` | Bilan de la prévision L1 en conditions réelles (mêmes indicateurs que le rapport). |
| `bulletins.py` | Bulletins grand public, prévisionniste et exploitant. |
| `sol.py` + `filtres_sol.json` | Courant induit « maintenant » dans chaque poste, d'après 6 magnétomètres, dont 5 au mieux en direct (voir plus bas). |
| `cap.py` | Messages d'alerte au format CAP 1.2 et flux Atom. |
| `alertes.py` | Décide s'il faut prévenir et envoie les alertes (issue GitHub, ntfy). |
| `.github/workflows/collecte.yml` | La tâche planifiée de GitHub : lance le collecteur toutes les 5 minutes. |
| `en_continu.py` | Pour tout faire tourner sur ton ordinateur, sans GitHub. |

## Option 1 : sur ton ordinateur (le plus simple pour essayer)

Il faut Python 3.9 ou plus récent.

1. Ouvre un terminal dans ce dossier.
2. Lance `python en_continu.py` (ou `python3 en_continu.py` sur Mac).
3. Ouvre http://localhost:8000 dans ton navigateur et clique **Direct**.

La page se met à jour toute seule chaque minute ; le collecteur tourne toutes les 5 minutes. Ctrl+C pour arrêter.

## Option 2 : en ligne avec GitHub (gratuit, tourne même quand ton PC est éteint)

GitHub héberge la page (GitHub Pages) et lance le collecteur toutes les 5 minutes (GitHub Actions). Gratuit pour un dépôt public.

1. **Compte.** Crée un compte sur https://github.com si tu n'en as pas.
2. **Dépôt.** En haut à droite : **+** → **New repository**. Nom : `veille-cig-france`. Coche **Public**. Clique **Create repository**.
3. **Fichiers.** Sur la page du dépôt : **Add file** → **Upload files**. Glisse `collecteur.py`, `en_continu.py`, `README.md`, et les dossiers `docs` et `demo`. Clique **Commit changes**.
4. **La tâche planifiée.** Le dossier `.github` est souvent caché par Windows et macOS, donc on le crée à la main : **Add file** → **Create new file**. Dans le nom, tape exactement `.github/workflows/collecte.yml` (les `/` créent les dossiers). Colle le contenu du fichier `collecte.yml` fourni, puis **Commit changes**.
5. **Autoriser le robot à écrire.** **Settings** → **Actions** → **General** → en bas, **Workflow permissions** → coche **Read and write permissions** → **Save**.
6. **Publier la page.** **Settings** → **Pages** → **Source** : *Deploy from a branch* → branche **main**, dossier **/docs** → **Save**. Après une ou deux minutes, l'adresse s'affiche : `https://<ton-pseudo>.github.io/veille-cig-france/`.
7. **Premier lancement.** Onglet **Actions** → accepte d'activer les workflows si on te le demande → clique **collecte** → **Run workflow**. Au bout d'une minute, une coche verte apparaît, et le fichier `docs/etat_courant.json` est créé.
8. Ouvre ton adresse GitHub Pages et clique **Direct**.

### Si quelque chose ne marche pas

- **Croix rouge dans Actions** : clique dessus pour lire le message. « Permission denied » ou « 403 » au moment du `git push` : refais l'étape 5.
- **La page affiche encore la démonstration** : le vrai fichier n'existe pas encore. Lance la collecte à la main (étape 7), puis attends 1 à 2 minutes que GitHub Pages se mette à jour.
- **« Attention : dernière mise à jour il y a … min »** : les lancements automatiques de GitHub peuvent prendre 5 à 15 minutes de retard aux heures chargées. Au-delà de 30 minutes, regarde l'onglet Actions.
- **GitHub désactive parfois les tâches planifiées** d'un dépôt resté sans activité pendant 60 jours : il suffit de la réactiver dans l'onglet Actions.
- **Une source en panne** (NOAA, INTERMAGNET) n'arrête pas les autres : la page indique « sources en erreur » en bas du bloc Direct.

## CME en route (horizon 1 à 3 jours)

Les coronographes (SOHO, STEREO-A, GOES CCOR-1) voient partir les éjections de masse coronale (CME). La NASA (CCMC) en mesure la vitesse et la direction, puis simule leur propagation avec le modèle WSA-ENLIL. Le collecteur lit ces simulations dans la base DONKI (`https://ccmc.gsfc.nasa.gov/DONKI-API/`, nouvelle adresse depuis le 30 septembre 2026), toutes les 30 minutes au plus.

Pour chaque CME attendue sur Terre, la page affiche :
- l'heure d'arrivée estimée du choc, avec une erreur typique de ±10 h (ordre de grandeur des bilans du CME Arrival Time Scoreboard de la CCMC) ;
- le Kp estimé par la simulation pour trois orientations du champ magnétique de la CME (angle d'horloge 90°, 135°, 180° : de « pas orienté sud » à « plein sud »), converti en dB/dt avec le modèle Kp du rapport ;
- la compression de la magnétopause (sous 6,6 rayons terrestres, elle passe sous l'orbite géostationnaire).

**Ce que ça montre :** on sait prévoir quand une CME arrive, pas avec quelle force. La force dépend surtout de l'orientation de son champ, qu'on ne mesure qu'à L1, 30 à 60 min avant l'impact. Une alerte « veille » est envoyée si le cas plein sud atteint l'orange.

Chaque simulation qui prévoit un impact est gardée dans `journal/cme_previsions.csv`. Comparée aux chocs détectés à L1 (journal des collectes), elle donnera l'erreur réelle sur l'heure d'arrivée.

## Collecte vraiment toutes les 5 minutes (déclencheur externe)

GitHub retarde les tâches planifiées des comptes gratuits : en pratique, 18 min en médiane entre deux collectes (jusqu'à 30 min). C'est gênant pour l'alerte de choc à L1, qui ne laisse que 30 à 60 min d'avance. Un lancement à la demande (« Run workflow »), lui, démarre en quelques secondes. On fait donc appuyer sur ce bouton toutes les 5 minutes par un service gratuit, cron-job.org. La tâche planifiée de GitHub reste en secours, toutes les 30 min (si cron-job.org s'arrête, la collecte continue, moins souvent).

1. **Jeton GitHub limité.** GitHub → photo de profil → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**. Nom : `cron veille-cig`. Expiration : une date après la soutenance. **Repository access** : *Only select repositories* → `veille-cig-france`. **Permissions** → **Repository permissions** → **Actions** : *Read and write*. **Generate token**, puis copie-le (il ne s'affiche qu'une fois). Ce jeton ne permet que de lancer les tâches de ce dépôt : il ne donne accès ni au code des autres dépôts ni au compte.
2. **Compte** sur https://cron-job.org (gratuit).
3. **Create cronjob** :
   - URL : `https://api.github.com/repos/Rom1cmoi/veille-cig-france/actions/workflows/collecte.yml/dispatches`
   - Exécution : toutes les 5 minutes.
4. Onglet **Advanced** :
   - Request method : `POST`
   - Headers : `Authorization` = `Bearer <ton jeton>` ; `Accept` = `application/vnd.github+json` ; `Content-Type` = `application/json`
   - Request body : `{"ref":"main"}`
5. **Test run** : la réponse doit être `204 No Content` (= GitHub a accepté). Dans l'onglet **Actions** du dépôt, une collecte « workflow_dispatch » apparaît aussitôt.

Erreurs possibles : `401` = jeton mal copié (vérifier le mot `Bearer` et l'espace) ; `403` ou `404` = jeton sans la permission Actions *Read and write*, ou pas limité au bon dépôt ; `422` = corps de requête incorrect.

## Réajustement du modèle L1 sur 41 tempêtes (20/10/2026)

Le modèle « vent solaire → dB/dt maximal de l'heure à Chambon » avait été ajusté sur 11 jours de tempête. Avant de le changer, on l'a **vérifié sur un échantillon presque quatre fois plus grand** : les 46 tempêtes de Kp 8- ou plus depuis 2000 (catalogue GFZ), dont 41 ont leurs données (vent solaire OMNI à la minute sur au moins 70 % de la tempête, Chambon complet ; octobre 2003 et mai 2024 gardées avec leurs heures disponibles). Données : `sondes/reajustement.py` → `reajustement/donnees/`.

| | Modèle d'origine | Réajusté (en service) |
|---|---|---|
| Ajusté sur | 11 jours de tempête | 41 tempêtes, 1 846 heures |
| Coefficients c0 ; c1 ; c2 ; c3 | −0,724 ; 0,294 ; 0,267 ; 0,126 | −0,598 ; 0,252 ; 0,286 ; 0,123 |
| Erreur typique (validation croisée, une tempête laissée de côté) | 0,325 dex (×2,1) | 0,304 dex (×2,0) |
| Sur les 31 tempêtes que l'ancien modèle n'avait jamais vues | erreur ×1,98, biais ×0,88, P90 couvre 94 % | erreur ×1,97, biais ×0,96, P90 couvre 92 % |
| Année 2024 rejouée : heures annoncées ≥ 30 nT/min | 71 | 49 |
| 2024 : fausses alertes à 30 nT/min / heures ≥ 30 annoncées | 72 % / 69 % | 61 % / 66 % |
| 2024 : épisodes, dépassements de l'orange annoncés, préavis | 43 ; 3 sur 3 ; 32 min | identiques |
| Tempête du 10-11/10/2026 (jamais vue) : surestimation, heures P90 ≥ orange | ×1,75 ; 3 h | ×1,6 ; 2 h |

Ce que la vérification apprend :
- l'ancien modèle **tenait** hors de son échantillon : le changement est un affinage, pas une correction ;
- l'erreur varie peu d'une tempête à l'autre (×0,6 à ×1,6 en moyenne par tempête) : elle vient surtout d'une heure à l'autre ;
- quand le modèle prévoit plus de 30 nT/min, la mesure vaut en moyenne la moitié (régression vers la moyenne d'une prévision bruitée ; une correction de pente ne change rien, pente 0,99) : la fausse alerte d'octobre 2026 n'est pas un cas isolé ;
- sur les 41 tempêtes, 6 des 17 heures au-delà de l'orange n'étaient annoncées par aucun des deux modèles : seule la mesure à Chambon (« Constat ») les rattrape.

Inchangés : la relation Kp → dB/dt (réajustée sur les mêmes tempêtes, elle donnerait un P90 plus bas aux grands Kp : 103 au lieu de 137 nT/min à Kp 9 ; à revoir après le test utilisateurs, dont une tâche en dépend), les bornes d'entrée du modèle et le calibrage par temps calme (toujours juste avec le nouveau modèle : biais ×1,03 sous 10 nT/min en 2024).

## Calibrage de la prévision L1 par temps calme

Le modèle « vent solaire → dB/dt » du rapport (chapitre 4) a été ajusté sur des jours de tempête. Par temps calme, il surestime d'un facteur 2, de façon très régulière : sur l'année 2024 rejouée, quand il prévoit moins de 5 nT/min (92 % des heures), on mesure 0,5 fois la prévision. Au-dessus de 10 nT/min, le rapport revient autour de 1, mais il change d'une heure à l'autre et d'une tempête à l'autre (de ×0,6 à ×1,6 en moyenne par tempête, sur 41 tempêtes) : cet écart-là ne peut pas être corrigé par un simple facteur.

Depuis le 12 octobre 2026, le collecteur corrige donc seulement les faibles prévisions (fonction `calibrer` de `collecteur.py`) :

| Médiane prévue brute | Correction |
|---|---|
| ≤ 4 nT/min | × 0,5 |
| 4 à 10 nT/min | facteur qui remonte progressivement (linéaire en log) de 0,5 à 1 |
| ≥ 10 nT/min | aucune |

- **Pourquoi une transition progressive :** avec une coupure nette, une prévision brute de 9,9 aurait affiché 5 et une de 10,1 aurait affiché 10,1.
- **Pourquoi les alertes ne peuvent pas changer :** au-dessus de 10 nT/min prévus, rien n'est modifié, donc le P90 ne change que sous 26 nT/min. Le seuil orange (68 nT/min) et le seuil de 30 nT/min des scores sont hors d'atteinte. Le rejeu de 2024 relancé le confirme : mêmes épisodes, mêmes préavis.
- **Ajustement et contrôle :** bornes et facteur ajustés sur 2024 (erreur typique 0,372 → 0,227 dex, rapport mesuré/prévu ×0,51 → ×0,99), contrôlés sur les 138 heures du direct d'octobre 2026, qui n'ont pas servi à l'ajustement (0,429 → 0,347 dex, ×0,53 → ×0,97).
- **Effet visible :** le « à surveiller : jaune » s'affiche 10 % des heures au lieu de 68 % (jaune réellement mesuré : 3 %).
- **Coût :** parmi les heures où le jaune a été mesuré, le P90 en annonçait 96 % avant, 80 % après.
- **Traçabilité :** la prévision brute reste enregistrée (`dbdt_med_brut`, `prevu_med_brut`). Les heures de `docs/historique.json` antérieures au calibrage ont été recalculées avec le même calibrage (`calibre_apres_coup`), pour que la validation en direct compare des prévisions homogènes.
- La prévision par l'indice Kp n'est pas modifiée.

## « Maintenant » : 6 magnétomètres, dont 5 au mieux en direct

La case « Maintenant » utilise le même calcul que les rejeux de mai 2024 et d'octobre 2003. Les champs mesurés à Hartland, Dourbes, Chambon-la-Forêt, Fürstenfeldbruck, Ebre et San Pablo-Toledo sont pondérés sur chaque tronçon de ligne, puis on passe par le sol EURHOM, les lignes 400 kV et la loi des nœuds. Toute cette chaîne est linéaire : elle se réduit à un filtre par poste, par observatoire et par composante (X, Y), long de 4 h, préparé une fois pour toutes (`calc/filtres_sol.py` dans le dossier du projet, résultat dans `filtres_sol.json`). Le collecteur (`sol.py`) applique ces filtres aux 5 dernières heures de mesures toutes les 10 min, en Python standard (moins d'une seconde).

Les filtres sont **causaux** : ils n'utilisent que le passé, ce qui permet de les appliquer en direct. Le calcul des rejeux, lui, travaille par FFT sur toute la tempête. Sur le 10 mai 2024, les deux suivent les mêmes variations (corrélation 0,97 sur des séries lissées sur 5 min), mais le maximum national est 0,8 fois plus faible avec les filtres. L'écart vient des variations de 1 à 2 min, que les deux méthodes ne traitent pas de la même façon.

Plusieurs observatoires publient avec des heures, voire des jours de retard. Pour chaque minute manquante, on prend la variation de l'observatoire disponible le plus proche ; Valentia (VAL, Irlande), Wingst (WNG) et San Fernando (SFS) servent de relais. La page indique quels observatoires étaient à jour, et `journal/sol_AAAA-MM.csv` le garde à chaque calcul. **Hartland n'est jamais disponible en direct** : le service public du BGS ne le diffuse qu'après 10 jours (embargo de 240 h, `DataEmbargoHours` dans `GetCapabilities`). En direct, il est donc toujours remplacé, et le calcul repose au mieux sur 5 magnétomètres mesurés sur 6. Il faut savoir qu'**il manque alors surtout le nord-ouest** (Hartland, et Dourbes quand il est en retard) : sur le 10 mai 2024, les remplacer par Chambon fait passer le maximum national de 11,8 à 8,8 A et le déplace de Brest à la vallée du Rhône. **Valentia le remplace** : publié sans embargo (environ 6 min de retard), c'est l'observatoire le plus proche de Hartland. Rejoué sur les données définitives (`diagnostic/valentia_tempetes.py`), il retrouve le pic du nord-ouest que Chambon manquait : le 10 mai 2024 à 23 h, 13,3 A à Brest pour 11,8 A réels (avec Chambon à la place de Hartland : 9,4 A, maximum déplacé à Cruas) ; le 30 octobre 2003 à 21 h 30, 9,3 A à Brest pour 9,8 A réels (avec Chambon : 5,6 A à Strasbourg). Ailleurs, l'écart moyen par poste reste inférieur à 0,1 A.

## Lecture ap30 pour l'exploitant

En plus du Kp (qui reste l'entrée des prévisions), le profil **Exploitant** affiche l'indice **ap30** du GFZ (et Hp30) : comme le Kp, une mesure de l'agitation magnétique de la planète, mais par demi-heure et sans plafond à 9 (Yamazaki et al., 2024 ; GFZ Potsdam, CC BY 4.0). Le collecteur lit les 24 dernières heures toutes les 10 min (`hpo.py`) ; le GFZ publie chaque demi-heure avec 30 à 60 min de retard.

Pour que ce chiffre parle, il est relié à Chambon sur les **46 tempêtes de Kp 8- ou plus depuis 2000** (4 421 demi-heures, données `sondes/hpo.py`) :

| ap30 (Hp30) | dB/dt maximal de la demi-heure à Chambon, médiane (P90) | ≥ jaune (6,8 nT/min) | ≥ orange (68 nT/min) |
|---|---|---|---|
| < 27 (< 4) | 1,7 (3,7) nT/min | 1 % | 0 % |
| 27–47 (4 à 5-) | 3,7 (7,7) | 15 % | 0 % |
| 48–79 (5 à 6-) | 5,7 (12) | 39 % | 0 % |
| 80–131 (6 à 7-) | 7,7 (17) | 61 % | 0 % |
| 132–206 (7 à 8-) | 13 (30) | 85 % | 1 % |
| 207–299 (8 à 9) | 19 (48) | 97 % | 4 % |
| ≥ 300 (> 9) | 34 (68) | 100 % | 10 % |

L'ap30 explique mieux le dB/dt d'une demi-heure que le Kp de la fenêtre de 3 h qui la contient (erreur ×1,7 au lieu de ×1,9 en validation croisée par tempête, r = 0,87 au lieu de 0,80). Mais c'est un indice planétaire, mesuré après coup : il **situe** la tempête, il ne la prévoit pas, et **l'orange ne se lit pas sur l'ap30 seul** (au mieux une demi-heure sur dix au-delà de 300). Le niveau du service reste celui des magnétomètres et du modèle L1.

## Gazoducs

En mode Gaz (bouton au-dessus de la carte), les 33 600 km du réseau de transport (NaTran, Teréga) sont colorés selon le potentiel tube-sol (PSP) induit, pour le même dB/dt que la carte électrique. Le calcul (dossier `calc` du projet, `gaz_reseau.py`) suit la méthode de Boteler (ligne de transmission à sources distribuées, schéma en pi, résolution nodale), avec le même sol EURHOM que pour le réseau électrique. Les paramètres des tubes ne sont pas publiés : cas de base DN 600, 12 mm, revêtement 10 µS/m², fourchette Monte-Carlo ×0,38 à ×1,7. Seuils provisoires : 2 V (jaune), 10 V (orange), 30 V (rouge), à calibrer avec les exploitants ; la protection cathodique tient le tube entre −0,85 et −1,2 V. Tracés : ODRÉ, Licence Ouverte (NaTran 2025, Teréga 2021).

## Bulletins et flux CAP

À chaque collecte, `bulletins.py` rédige trois bulletins, affichés en mode Direct et joints aux alertes :
- **grand public** : la couleur et ce qu'elle veut dire, en heure de Paris, sans jargon ;
- **prévisionniste** : mesures et prévisions avec leurs incertitudes (vent solaire, choc, Kp, CME, Chambon, validation) ;
- **exploitant** : courant estimé au poste le plus exposé (Cruas probable, avec la fourchette Monte-Carlo) et mesures envisageables selon le niveau, à valider avec l'exploitant.

Comme le badge de la page, chaque bulletin annonce le **niveau probable** (dB/dt médian, direction 150°) et ajoute le **cas le plus défavorable** (P90, direction la plus défavorable) quand il est plus grave. Rejoué sur 2024, le cas défavorable aurait mis la France en jaune 71 % des heures, pour 3,5 % d'heures réellement au-dessus du seuil ; le niveau probable donne 3,3 %. Les alertes, elles, restent déclenchées sur le cas défavorable.

Chaque ouverture, aggravation ou fin d'épisode produit aussi un message **CAP 1.2** (Common Alerting Protocol, le format des systèmes d'alerte), dans `docs/cap/`, listé par le flux Atom `docs/cap.atom` (comme Meteoalarm). Statut « Exercise » : ce démonstrateur n'est pas un service officiel.

## La page selon le profil

« Je suis » adapte la page à son lecteur. Le **grand public** voit le niveau, quelques tirets (ce qu'il doit faire, l'effet sur le réseau, les régions concernées, l'éruption solaire à venir), la carte, et un court lexique (tempête solaire, courant induit, vigilance, Kp). Le reste (horizons séparés, détail des éruptions, comparaison des tempêtes rejouées) est replié, et les simulations sont réservées aux profils techniques. En direct, sa couleur est la pire entre la mesure actuelle et la prévision de l'heure qui vient : une seule couleur, qui ne contredit pas la case « Maintenant ». Version du 19/10/2026, après les retours du test utilisateurs (« trop de texte », « le Kp, pas compris »). Prévisionniste et exploitant gardent toute la page.

## Alertes

Le collecteur prévient tout seul quand il se passe quelque chose (fichier `alertes.py`).

**Quand ?** Dès qu'un de ces signaux apparaît :

| Signal | Condition |
|---|---|
| CME en route | Simulation WSA-ENLIL : Kp « plein sud » qui donnerait l'orange (Kp 8 ou plus) |
| Choc à L1 | Saut brutal de pression ET de vitesse (≥ 20 km/s) du vent solaire, avec un champ magnétique au moins 1,2 fois plus fort : arrivée sur Terre dans 15 à 60 min |
| Veille, Pré-alerte ou Constat orange | dB/dt (P90 prévu, ou mesuré) ≥ 68 nT/min, soit 10 A par phase au poste le plus exposé |
| Rouge | dB/dt ≥ 509 nT/min, soit 75 A |

**Possible ou probable ?** Une prévision (choc, pré-alerte L1, veille Kp) est dite **probable** quand la prévision médiane atteint déjà le seuil, **possible** quand seul le cas défavorable (P90) l'atteint. Une veille CME est toujours « possible » : l'orientation de son champ, qui fait sa force, n'est connue qu'à L1. Un constat à Chambon est mesuré, donc certain. Rien n'est supprimé : le « possible » part toujours, car c'est lui qui donne le préavis, mais avec « POSSIBLE » dans le titre et une notification ntfy de priorité normale au lieu de haute. Le passage à « probable » envoie un nouveau message.

| Rejoué sur | Notifications | dont prioritaires | Vraies alertes perdues |
|---|---|---|---|
| 2024 (année entière) | 59 (61 avec le modèle d'origine) | 2, toutes deux pour la tempête de mai (constat orange, pré-alerte probable) | aucune : mêmes épisodes, mêmes préavis |
| 10-11 octobre 2026 | 3 | 1 (pré-alerte probable, à tort : la médiane elle-même surestimait) | aucune |

En mai 2024, la pré-alerte « possible » est partie 32 min avant le premier dépassement de l'orange ; le « probable » n'est arrivé qu'après (18 h 05). Garder les deux degrés est donc nécessaire : le premier donne le préavis, le second la confiance. Le message CAP suit la même logique (certitude « Possible » ou « Likely »).

**Comment ?** Un épisode s'ouvre au premier signal : une *issue* GitHub est créée dans le dépôt (onglet **Issues**), et GitHub t'envoie une notification (e-mail, appli GitHub). Chaque nouveau signal ou aggravation ajoute un commentaire, donc une nouvelle notification. Après 3 h sans signal, l'épisode se ferme avec un bilan (dB/dt prévu et mesuré maximaux). L'onglet Issues devient ainsi le journal des épisodes.

**Tester :** onglet **Actions** → **collecte** → **Run workflow** → coche **Envoyer une alerte de test** → **Run workflow**. Une issue « [TEST] » est créée puis fermée aussitôt.

**Option : notifications push sur téléphone ou iPad (ntfy)**

1. Installe l'appli gratuite **ntfy** (App Store ou Google Play).
2. Dans l'appli : **+** → choisis un nom de sujet difficile à deviner (par exemple `veille-cig-` suivi de lettres au hasard) → **Subscribe**. Toute personne qui connaît ce nom peut lire les messages : ne le publie pas.
3. Sur GitHub : **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Nom : `NTFY_TOPIC`. Valeur : le nom du sujet. **Add secret**.
4. Lance le test ci-dessus : la notification arrive sur l'appareil.

Sur ton ordinateur (`en_continu.py`), rien n'est envoyé : les alertes sont seulement affichées dans le terminal.

**Contre le bruit des satellites.** Le plasma de SOLAR-1 donne des minutes isolées fausses (densité ×2 à ×6, vitesse qui saute en même temps). Le collecteur passe donc vitesse et densité dans une médiane glissante de 5 minutes, qui efface une minute isolée mais garde un vrai choc ; et il borne les entrées du modèle L1 au domaine où il a été ajusté (√P ≤ 7,1 nPa^½, saut ≤ 3,8, Newell ≤ 1,3·10⁵). Pendant un épisode, un nouveau choc qui n'aggrave pas le niveau n'envoie plus de message : il est compté dans le bilan de fin. Rejouée avec ces règles, la tempête du 10-11 octobre 2026 donne 2 épisodes et 4 messages au lieu de 5 épisodes et 38 messages.

**Faux choc du 29/11/2026.** À 09 h 40 UTC, l'outil a annoncé un choc qui n'existait pas : les deux dernières minutes reçues de SOLAR-1, encore provisoires, portaient une pression de 1,4 nPa au lieu de 0,4, corrigée par la NOAA cinq minutes plus tard. En bout de série, la médiane ne voit que le passé et ne pouvait pas l'effacer. Deux règles depuis : les 2 dernières minutes ne servent pas à mesurer un saut (un vrai saut est vu 2 minutes plus tard), et un choc doit aussi faire monter le champ magnétique d'au moins 20 % (critère des catalogues de chocs ; le champ est mesuré par un autre instrument que le plasma, qui ne se trompe pas en même temps). Effet mesuré : sur l'archive temps réel d'octobre-novembre 2026, 2 chocs annoncés au lieu de 6 (le vrai choc du 10 octobre est gardé) ; sur 2024 rejouée, les 5 chocs détectés le restent, les fausses détections passent de 21 à 8 (0,7 par mois au lieu de 1,8) et les épisodes d'alerte de 43 à 35, sans changement pour les dépassements orange ; le préavis de choc perd 5 à 10 minutes sur certains épisodes au-dessus de 30 nT/min.

## Sources en panne et constat de secours

Du 21/10/2026 au 03/11/2026, le serveur INTERMAGNET du BGS n'a plus publié Chambon-la-Forêt (ni San Pablo-Toledo, San Fernando, Ebre ; Hartland, lui, n'est jamais diffusé en direct), et personne ne l'a vu pendant 13 jours. Diagnostic : `diagnostic/observatoires.py` (même requête pour chaque observatoire : Dourbes, Fürstenfeldbruck et Wingst répondaient, les autres non). Deux protections depuis :

- **Alerte « source en panne »** (`sante.py`) : à chaque collecte, l'instant de la dernière donnée valide de chaque source est noté dans `docs/sources.json`. Au-delà du délai, une issue « [SOURCE] … » s'ouvre (donc un e-mail), une seule fois, et se ferme quand la source revient. Délais : vent solaire 1 h, Chambon 6 h, ap30 6 h, Kp 12 h, CME 24 h, magnétomètres voisins 24 h avec moins de 3 sur 6 à jour. Ces issues ne comptent pas comme des épisodes de tempête.
- **Constat de secours** : si Chambon n'a rien publié depuis plus d'une heure, le constat se fait sur l'observatoire à jour le plus proche (Dourbes, puis Fürstenfeldbruck, puis Wingst), signalé sur la page, dans les bulletins et dans le titre des alertes. Ces observatoires, plus au nord, mesurent en général un dB/dt un peu plus fort : l'erreur va dans le sens prudent. La validation horaire de la prévision, ajustée sur Chambon, est suspendue pendant ce temps.

## Journal et validation sur la durée

Chaque collecte laisse une trace dans le dossier `journal/` :

| Fichier | Contenu |
|---|---|
| `journal/collectes_AAAA-MM.csv` | Une ligne par collecte : ce que l'outil disait à cet instant (vent solaire, choc, dB/dt prévus, Kp, Chambon, alerte). |
| `journal/l1/l1_AAAA-MM-JJ.csv` | Les mesures brutes à la minute du satellite actif à L1. La NOAA ne les garde en ligne que quelques jours, et OMNI (utilisé dans le rapport) est une série retraitée : ce sont ces données temps réel, avec leur bruit, qu'il faut garder pour juger l'outil. |
| `journal/sol_AAAA-MM.csv` | Toutes les 10 min : courant maximal calculé sur la dernière heure d'après les magnétomètres, poste et heure du maximum, part de minutes réellement mesurées par observatoire. |
| `docs/historique.json` | Une ligne par heure : prévision L1 émise en début d'heure, puis dB/dt maximal mesuré à Chambon. Rien n'est effacé : c'est le jeu de validation. |

`validation.py` calcule sur cet historique les mêmes indicateurs que le chapitre 4 du rapport (corrélation, RMSE, biais, couverture du P90, POD et FAR de l'alerte à 30 nT/min). Le bilan s'affiche dans le bloc « Auto-validation » du mode Direct, à côté des valeurs du rapport. Pour l'afficher dans un terminal : `python validation.py`.

Les données de Chambon ne sont pas archivées : les données définitives se récupèrent plus tard sur INTERMAGNET.

## Ce qu'il faut savoir sur les données

- **Vent solaire.** La NOAA mélange plusieurs satellites ; le collecteur garde, minute par minute, celui que la NOAA marque comme actif (aujourd'hui SOLAR-1). Les modèles du rapport ont été ajustés sur OMNI, une série retraitée : en temps réel, les mesures sont plus bruitées.
- **Chambon.** Les données en direct sont provisoires (« variation ») et arrivent avec environ 15 minutes de retard ; les minutes manquantes valent 99999 et sont ignorées.
- **Pression dynamique.** Calculée comme P = 2·10⁻⁶ n V² (nPa), à quelques pour cent de la valeur OMNI.
- **Démonstration.** Les instants « à L1 » y sont reconstitués en reculant les données OMNI du délai L1 → Terre : l'heure d'arrivée affichée retombe donc en partie par construction sur la vraie (17 h 07). Le Kp « prévu » de la démonstration est le Kp observé ensuite.
- **Ce que l'outil ne fait toujours pas** : il n'est pas validé contre des courants mesurés (il faut RTE), et les paramètres des postes restent supposés.

## Mettre à jour la page

La page `docs/cig.html` est produite par les scripts du projet (`build_outil.py`). Si tu modifies l'outil, régénère-la et remplace ce fichier. Les coefficients des modèles de prévision sont en haut de `collecteur.py`.
