/* =====================================================================
   satellites_affichage.js : outil satellites (recherche, orbite, densité, protons)
   Dépend de :
     - satellites_donnees.js -> recupererProtons(), URL_PRIMARY_P_1DAY
     - satellites.js
   satellites_donnees.js, puis satellites_affichage.js, juste avant </body>.
   ===================================================================== */

/* ---------- Constantes ---------- */
const MU = 398600.4418;            // km³/s², paramètre gravitationnel terrestre
const R_TERRE = 6378.137;          // km, rayon équatorial
const DUREE_CACHE_MS = 2 * 60 * 60 * 1000;   // cache CelesTrak : 2 h
const URL_SERVEUR = API_BASE_URL; // serveur local de densité

const SEUILS_S = [
  { min: 100000, niveau: "S5", libelle: "Extrême", couleur: "#8b0000" },
  { min: 10000,  niveau: "S4", libelle: "Sévère",  couleur: "#d03b3b" },
  { min: 1000,   niveau: "S3", libelle: "Fort",    couleur: "#ec835a" },
  { min: 100,    niveau: "S2", libelle: "Modéré",  couleur: "#fab219" },
  { min: 10,     niveau: "S1", libelle: "Mineur",  couleur: "#c8c81e" },
  { min: 0,      niveau: "S0", libelle: "Calme",   couleur: "#0ca30c" }
];

const SEUILS_Electrons = [
  { min: 1000,   libelle: "Fort",    couleur: "#EDA240", couleur_text : "#FFFFFF"},
  { min: 0,      libelle: "Calme",   couleur: "#0ca30c", couleur_text : "#FFFFFF"}
];

const SEUILS_Fluence_E = [
  { min: 1000000000,    libelle: "Fort",    couleur: "#8b0000", couleur_text : "#FFFFFF"},
  { min: 100000000,     libelle: "Modéré",    couleur: "#EDE132", couleur_text : "#FFFFFF"},
  { min: 0,             libelle: "Calme",   couleur: "#0ca30c", couleur_text : "#FFFFFF"}
];

const RECO_PROTONS = {
  S0: { impact: "Aucun évènement significatif.", actions: ["Surveillance de routine."] },
  S1: { impact: "Événement mineur. Impact limité. Possibilité d'erreurs mémoire et de bruit sur les capteurs.",
        actions: ["Prévenir l'équipe d'astreinte.", "Surveiller les erreurs mémoire EDAC et la télémétrie."] },
  S2: { impact: "Evènement modéré. Risque accru d'erreurs mémoire et de bruit. Légère dégradation des panneaux solaires", 
        actions: ["Surveiller les erreurs mémoire EDAC et la télémétrie.", "Reporter les opérations non essentielles.", "Vérifier les procédures de reprise."] },
  S3: { impact: "Evènement fort. Risque notable d'erreurs mémoire, du redémarrage de l'ordinateur de bord et de perte de pointage",
        actions: ["Equipe en alerte renforcée.", "Reporter les manoeuvres non critiques.", "Envisager de mettre en veille ou de couper les instruments sensibles.", "Prévoir un contrôle de l'état du satellite"] },
  S4: { impact: "Evènement sévère. Risque élevé de panne électronique, de perte d'attitde et d'anomalies sur le satellite.", 
        actions: ["Mettre en veille ou couper les instruments sensibles.", "Surveillance et contrôles constants de la télémétrie", "Préparer la reprises après la fin de l'évènement."] },
  S5: { impact: "Evènement extrême. Risque très élevé de perte satellite ou d'instruments, de pannes majeures ou de perte de contrôle. Dégradation importante des pannneaux solaires.", 
        actions: ["Activer plan de crise.", "Mettre le satellite dans la configuration la plus protégée possible.", "Suspendre toute opération non vitale.", "Surveillance constante et préparation de la reprise.", "Bilan de santé complet du satellite après l'évènement."] }
};

const RECO_TENDANCE = {
  "En hausse": "Pic pas encore atteint. Anticiper un niveau supérieur.",
  "Stable":    "Flux stable depuis 3 h.",
  "En baisse": "Flux en baisse. Maintenir vigilance jusqu'à être durablement sous le seuil S1."
};

const RECO_ELECTRONS = {
  "Calme": {
    impact: "Flux faible : risque de charge interne négligeable.",
    actions: ["Surveillance de routine."]
  },
  "Fort": {
    impact: "Flux élevé : risque accru de charge interne en orbite GEO/MEO.",
    actions: [
      "Alerter l'équipe de vol.",
      "Surveiller les anomalies de télémétrie et les événements ESD.",
      "Reporter les manœuvres et opérations non critiques."
    ]
  }
};

const RECO_FLUENCE = {
  "Calme": null,
  "Modéré": {
    impact: "Fluence électronique cumulée sur 72 h élevée. La charge interne s'accumule.",
    actions: [
      "Renforcer la surveillance de la télémétrie pendant les prochains jours.",
      "Éviter les opérations à risque non urgentes."
    ]
  },
  "Fort": {
    impact: "Fluence électronique cumulée sur 72 h très élevée. Risque important de décharges internes pour les satellites en GEO/MEO.",
    actions: [
      "Alerte renforcée de l'équipe de vol.",
      "Suspendre les opérations non critiques.",
      "Préparer les procédures de reprise en cas d'anomalie.",
      "Contrôler la santé du satellite à la fin de l'évènement."
    ]
  }
};

/* ---------- Utilitaires ---------- */
function esc(s) {
  const T = {
    "&": "&" + "amp;",
    "<": "&" + "lt;",
    ">": "&" + "gt;",
    '"': "&" + "quot;",
    "'": "&" + "#39;"
  };
  return String(s ?? "").replace(/[&<>"']/g, c => T[c]);
}
function normaliser(texte) {
  return texte.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

function formaterDate(date) {
  return date.toISOString().replace("T", " ").replace(".000Z", " UTC");
}

function formaterDensite(rho) {
  if (rho === null || rho === undefined) return "indisponible";
  const [mantisse, exposant] = rho.toExponential(2).split("e");
  return `${mantisse} × 10<sup>${parseInt(exposant, 10)}</sup> <span class="unite">kg/m³</span>`;
}

function trouverSeuil(flux, arr) {
  return arr.find(s => flux >= s.min);
}

/* Orbite déduite de l'altitude réelle (indépendant du texte du catalogue) */
function typeOrbite(m) {
  const alt = m.entrees.altKm;
  if (alt < 2000)  return "LEO";
  if (alt < 35000) return "MEO";
  return "GEO";
}

/* ---------- Entrées temporelles ---------- */
function dateEntrees(date = new Date()) {
  const debutAnnee = Date.UTC(date.getUTCFullYear(), 0, 0);
  return {
    date,
    annee: date.getUTCFullYear(),
    doy: Math.floor((date.getTime() - debutAnnee) / 86400000),
    heureUTC: date.getUTCHours()
            + date.getUTCMinutes() / 60
            + date.getUTCSeconds() / 3600
  };
}

/* ---------- Historique des missions sélectionnées ---------- */
const CLE_HISTORIQUE = "historique_missions";
const HISTORIQUE_MAX = 15;

function lireHistorique() {
  try {
    return JSON.parse(localStorage.getItem(CLE_HISTORIQUE)) || [];
  } catch {
    return [];
  }
}

function ajouterHistorique(sat) {
  // On retire l'éventuel doublon, puis on place la mission en tête
  const h = lireHistorique().filter(s => String(s.noradId) !== String(sat.noradId));
  h.unshift(sat);
  localStorage.setItem(CLE_HISTORIQUE, JSON.stringify(h.slice(0, HISTORIQUE_MAX)));
}

/* ---------- Barre de recherche ---------- */
const champ = document.getElementById("recherche");
const liste = document.getElementById("resultats");
const boutonListe = document.getElementById("bouton-liste");

function afficherResultats(missions, messageVide = "Aucune mission trouvée", modeHistorique = false) {
  liste.innerHTML = "";

  if (missions.length === 0) {
    const li = document.createElement("li");
    li.textContent = messageVide;
    liste.appendChild(li);
    return;
  }

  missions.forEach(sat => {
    const li = document.createElement("li");
    li.className = "ligne-mission";

    const texte = document.createElement("span");
    texte.textContent = `${sat.nom} (${sat.noradId})`;
    texte.className = "texte-mission";
    texte.addEventListener("click", () => ajouterSatellite(sat));
    li.appendChild(texte);

    if (modeHistorique) {
      const croix = document.createElement("button");
      croix.type = "button";
      croix.className = "bouton-supprimer";
      croix.textContent = "×";
      croix.title = "Retirer de l'historique";
      croix.addEventListener("click", (e) => {
        e.stopPropagation();          // évite de sélectionner la mission
        retirerHistorique(sat.noradId);
        afficherHistorique();         // rafraîchit la liste
      });
      li.appendChild(croix);
    }

    liste.appendChild(li);
  });

  // Bouton "Effacer l'historique" en bas de liste
  if (modeHistorique) {
    const li = document.createElement("li");
    li.className = "ligne-effacer";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "bouton-effacer";
    btn.textContent = "Effacer l'historique";
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      viderHistorique();
      afficherHistorique();
    });
    li.appendChild(btn);
    liste.appendChild(li);
  }
}

function afficherHistorique() {
  afficherResultats(
    lireHistorique(),
    "Aucune mission récente.",
    true
  );
}

function retirerHistorique(noradId) {
  const h = lireHistorique().filter(s => String(s.noradId) !== String(noradId));
  localStorage.setItem(CLE_HISTORIQUE, JSON.stringify(h));
}

function viderHistorique() {
  localStorage.removeItem(CLE_HISTORIQUE);
}

if (champ && liste) {
  let minuteur;

  // Saisie : recherche sur CelesTrak (ou retour à l'historique si le champ est vidé)
  champ.addEventListener("input", () => {
    const texte = champ.value.trim();
    clearTimeout(minuteur);

    if (texte.length === 0) {
      afficherHistorique();
      return;
    }
    if (texte.length < 3) {
      afficherResultats([], "Tapez au moins 3 caractères...");
      return;
    }

    afficherResultats([], "Recherche en cours...");

    minuteur = setTimeout(async () => {
      try {
        const resultats = await rechercherSatcat(texte);
        if (champ.value.trim() !== texte) return; // l'utilisateur a continué à taper
        afficherResultats(resultats);
      } catch (e) {
        console.warn("SATCAT indisponible :", e);
        if (champ.value.trim() === texte) {
          afficherResultats([], "Service CelesTrak indisponible");
        }
      }
    }, 400);
  });

  // Clic dans la barre : si vide, on montre l'historique
  champ.addEventListener("focus", () => {
    if (!champ.value.trim()) afficherHistorique();
  });

  // Bouton flèche : ouvre/ferme la liste (historique)
  if (boutonListe) {
    boutonListe.addEventListener("click", (e) => {
      e.stopPropagation();
      if (liste.children.length > 0) {
        liste.innerHTML = "";
      } else {
        champ.value = "";
        afficherHistorique();
      }
    });
  }

  // Clic ailleurs : ferme la liste
  document.addEventListener("click", (e) => {
    const conteneur = document.getElementById("recherche-conteneur");
    if (conteneur && !conteneur.contains(e.target)) liste.innerHTML = "";
  });
}

const SATCAT_URL = "https://celestrak.org/satcat/records.php";
const CACHE_DUREE_MS = 24 * 60 * 60 * 1000; // 24 h

// Déduit le régime orbital à partir des données du SATCAT
function deduireRegime(obj) {
  const periode = parseFloat(obj.PERIOD);       // minutes
  const apogee = parseFloat(obj.APOGEE);        // km
  const perigee = parseFloat(obj.PERIGEE);      // km
  const incl = parseFloat(obj.INCLINATION);     // degrés

  if (isNaN(periode)) return "Inconnu";
  if (periode >= 1430 && periode <= 1450 && incl < 20) return "GEO";
  if (apogee < 2000) return "LEO";
  if (perigee > 2000 && apogee < 35000 && periode < 1430) return "MEO";
  if (periode > 1450 || apogee > 36000) return "HEO";
  return "Autre";
}

// Convertit un enregistrement SATCAT vers le format de ton catalogue
function convertirObjet(obj) {
  const nom = obj.OBJECT_NAME;
  return {
    nom: nom,
    noradId: obj.NORAD_CAT_ID,
    alias: [nom.toLowerCase(), nom.toLowerCase().replace(/[-_]/g, " ")],
    regime: deduireRegime(obj),
    lancement: obj.LAUNCH_DATE,
    statut: obj.OPS_STATUS_CODE,
    type: obj.OBJECT_TYPE
  };
}

// (5) Ordre des résultats : nom qui commence par le texte tapé, puis charge utile (PAY) en service, puis lancement
// le plus récent. Exemple : « ISS » donne ISS (ZARYA) avant UME (ISS), un satellite japonais de 1976.
function trierResultats(liste, terme) {
  const t = normaliser(terme.trim());
  const rang = (s) => [normaliser(s.nom).startsWith(t) ? 0 : 1,
                       s.type === "PAY" ? 0 : 1,
                       ["+", "P", "B", "S", "X"].includes(s.statut) ? 0 : 1];
  return [...liste].sort((x, y) => {
    const a = rang(x), b = rang(y);
    for (let k = 0; k < a.length; k++) if (a[k] !== b[k]) return a[k] - b[k];
    return String(y.lancement || "").localeCompare(String(x.lancement || ""));
  });
}

// Recherche par nom dans le SATCAT, avec cache localStorage
async function rechercherSatcat(terme, max = 25) {
  const cle = "satcat_" + terme.toLowerCase();

  // 1. Cache
  const enCache = localStorage.getItem(cle);
  if (enCache) {
    const { date, donnees } = JSON.parse(enCache);
    if (Date.now() - date < CACHE_DUREE_MS) return trierResultats(donnees, terme);
  }

  // 2. Requête
  const url = `${SATCAT_URL}?NAME=${encodeURIComponent(terme)}&MAX=${max}&FORMAT=JSON`;
  const reponse = await fetch(url);
  if (!reponse.ok) throw new Error("SATCAT : erreur HTTP " + reponse.status);

  const brut = await reponse.json();
  if (!Array.isArray(brut)) return [];

  // 3. Filtre : on retire les objets retombés (DECAY_DATE renseignée)
  const resultats = brut
    .filter(o => !o.DECAY_DATE)
    .map(convertirObjet);

  // 4. Sauvegarde en cache
  localStorage.setItem(cle, JSON.stringify({ date: Date.now(), donnees: resultats }));
  return trierResultats(resultats, terme);
}

/* ---------- CelesTrak : orbite ---------- */
function calculerOrbite(gp) {
  const n = gp.MEAN_MOTION * 2 * Math.PI / 86400;   // rad/s
  const a = Math.cbrt(MU / (n * n));                // demi-grand axe (km)
  const e = gp.ECCENTRICITY;
  return {
    perigee: a * (1 - e) - R_TERRE,
    apogee:  a * (1 + e) - R_TERRE,
    inclinaison: gp.INCLINATION,
    periode: 1440 / gp.MEAN_MOTION,
    epoque: gp.EPOCH
  };
}

function lireCache(noradId) {
  try {
    const brut = localStorage.getItem(`orbite_${noradId}`);
    if (!brut) return null;
    const { horodatage, donnees } = JSON.parse(brut);
    if (Date.now() - horodatage > DUREE_CACHE_MS) return null;
    return donnees;
  } catch {
    return null;
  }
}

function ecrireCache(noradId, donnees) {
  try {
    localStorage.setItem(
      `orbite_${noradId}`,
      JSON.stringify({ horodatage: Date.now(), donnees })
    );
  } catch { /* stockage plein ou indisponible : on continue sans cache */ }
}

async function chargerGP(noradId) {
  const enCache = lireCache(noradId);
  if (enCache) {
    console.log(`GP ${noradId} : depuis le cache`);
    return enCache;
  }
  console.log(`GP ${noradId} : appel CelesTrak`);
  const url = `https://celestrak.org/NORAD/elements/gp.php?CATNR=${noradId}&FORMAT=JSON`;
  const reponse = await fetch(url, { signal: AbortSignal.timeout(15000) });
  if (!reponse.ok) throw new Error("Erreur CelesTrak : " + reponse.status);
  const donnees = await reponse.json();
  if (!donnees.length) throw new Error("Satellite introuvable");
  ecrireCache(noradId, donnees[0]);
  return donnees[0];
}

/* ---------- Position, LAST, entrées MSIS ---------- */
function positionSatellite(gp, date = new Date()) {
  const satrec = satellite.json2satrec(gp);
  const pv = satellite.propagate(satrec, date);
  if (!pv.position) throw new Error("Propagation impossible (éléments trop anciens ?).");
  const gmst = satellite.gstime(date);
  const geo = satellite.eciToGeodetic(pv.position, gmst);
  return {
    lat: satellite.degreesLat(geo.latitude),
    lon: satellite.degreesLong(geo.longitude),
    altKm: geo.height
  };
}

function calculerLAST(date, lonDeg) {
  const utcHeures = date.getUTCHours()
                  + date.getUTCMinutes() / 60
                  + date.getUTCSeconds() / 3600;
  let last = utcHeures + lonDeg / 15;
  return ((last % 24) + 24) % 24;
}

function calculerEntreesMSIS(gp, date = new Date()) {
  const pos = positionSatellite(gp, date);
  return { ...dateEntrees(date), ...pos, last: calculerLAST(date, pos.lon) };
}

/* ---------- Serveur local : densité atmosphérique ---------- */
async function chargerDensite(entrees) {
  const dateISO = new Date().toISOString().slice(0, 16);   // ex : 2026-11-08T16:31
  const url = `${URL_SERVEUR}/densite`
    + `?lat=${entrees.lat}&lon=${entrees.lon}`
    + `&alt=${entrees.altKm}&date=${dateISO}`;
  const reponse = await fetch(url);
  if (!reponse.ok) throw new Error("Erreur serveur densité : " + reponse.status);
  const data = await reponse.json();
  return data.densite_kg_m3;
}

/* ---------- Bandeau et sélection d'un satellite ---------- */
const MAX_SATELLITES = 8;
const CLE_SELECTION = "satellites_selectionnes";
const selection = new Map(); // noradId -> { sat, etat, gp, orbite, entrees, densite, calculeLe, erreur }

function sauverSelection() {
  try {
    localStorage.setItem(CLE_SELECTION,
      JSON.stringify([...selection.values()].map(e => e.sat)));
  } catch {}
}

function lireSelection() {
  try { return JSON.parse(localStorage.getItem(CLE_SELECTION)) || []; }
  catch { return []; }
}

function ajouterSatellite(sat) {
  const id = String(sat.noradId);
  champ.value = "";
  liste.innerHTML = "";
  if (selection.has(id)) return;
  if (selection.size >= MAX_SATELLITES) {
    alert(`Maximum ${MAX_SATELLITES} satellites.`);
    return;
  }
  ajouterHistorique(sat);
  selection.set(id, { sat, etat: "chargement" });
  sauverSelection();
  rendreGrille();
  chargerSatellite(id);
}

function retirerSatellite(id) {
  selection.delete(String(id));
  sauverSelection();
  rendreGrille();
}

async function chargerSatellite(id) {
  const entree = selection.get(id);
  if (!entree) return;
  entree.etat = "chargement";
  majCarte(id);
  try {
    const gp = await chargerGP(entree.sat.noradId);
    const orbite = calculerOrbite(gp);
    const entrees = calculerEntreesMSIS(gp);
    let densite = null;
    // (4) la traînée ne concerne que l'orbite basse : pas de requête au serveur de densité pour MEO et GEO
    if (typeOrbite({ entrees }) === "LEO") {
      try { densite = await chargerDensite(entrees); }
      catch (err) { console.warn("Densité indisponible :", err.message); }
    }
    if (!selection.has(id)) return; // retiré pendant le chargement
    Object.assign(entree, { gp, orbite, entrees, densite,
                            calculeLe: new Date(), etat: "ok", erreur: null });
  } catch (err) {
    if (!selection.has(id)) return;
    Object.assign(entree, { etat: "erreur", erreur: err.message });
  }
  majCarte(id);
  majSectionGeo();
}

function actualiserTout() {
  [...selection.keys()].forEach(chargerSatellite);
}

function regimeAffiche(e) {
  return e.entrees ? typeOrbite(e) : (e.sat.regime || "?");
}

function htmlCarte(id, e) {
  const s = e.sat;
  let corps;
  if (e.etat === "chargement") {
    corps = `<p class="message">Chargement…</p>`;
  } else if (e.etat === "erreur") {
    corps = `<p class="sat-erreur">${esc(e.erreur)}</p>
             <button class="sat-reessayer" data-id="${esc(id)}">Réessayer</button>`;
  } else {
    const o = e.orbite, p = e.entrees, reg = regimeAffiche(e);
    const trainee = reg === "LEO"
      ? `<div class="sat-densite">${formaterDensite(e.densite)}</div>
         <div class="sat-meta">Densité atmosphérique à la position actuelle</div>`
      : `<div class="sat-meta">Traînée non applicable (${esc(reg)}).</div>`;
    corps = `
      <div class="sat-risques" data-bilan="${esc(id)}">${bilanSatellite(e)}</div>
      ${trainee}
      <div class="sat-ligne"><span>Périgée / Apogée</span><span>${o.perigee.toFixed(0)} / ${o.apogee.toFixed(0)} km</span></div>
      <div class="sat-ligne"><span>Inclinaison</span><span>${o.inclinaison.toFixed(1)}°</span></div>
      <div class="sat-ligne"><span>Position</span><span>${p.lat.toFixed(1)}°, ${p.lon.toFixed(1)}°</span></div>
      <div class="sat-ligne"><span>Altitude</span><span>${p.altKm.toFixed(0)} km</span></div>
      <div class="sat-meta">Éléments orbitaux : ${esc(o.epoque)}<br>
      Calculé : ${formaterDate(e.calculeLe)}</div>`;
  }
  return `
    <article class="sat-card ${e.etat === "chargement" ? "chargement" : ""}" data-id="${esc(id)}">
      <header>
        <div>
          <h3>${esc(s.nom)}</h3>
          <div class="sat-meta">NORAD ${esc(id)} · ${esc(e.etat === "ok" ? regimeAffiche(e) : s.regime)}${s.operateur ? " · " + esc(s.operateur) : ""}</div>
        </div>
        <button class="sat-retirer" data-id="${esc(id)}" aria-label="Retirer ${esc(s.nom)}">✕</button>
      </header>
      ${corps}
    </article>`;
}

let hp30Courant = null;          // dernière valeur de Hp30 (collecteur du site)

function bilanSatellite(e) {
  if (e.etat !== "ok") return "";
  const reg = regimeAffiche(e), L = [];
  const ligne = (n, titre, txt) =>
    `<div class="sat-r"><span class="sat-n n${n === null ? "x" : n}">${titre}</span><span>${txt}</span></div>`;
  const S = niveauP10Courant ? parseInt(niveauP10Courant.slice(1), 10) : null;
  const nS = S === null ? null : S === 0 ? 0 : S <= 2 ? (S === 1 ? 1 : 2) : 3;
  if (reg === "LEO") {
    const h = hp30Courant, hp = h === null ? "" : " (Hp30 " + h.toLocaleString("fr-FR", { maximumFractionDigits: 1 }) + ")";
    if (h === null) L.push(ligne(null, "Traînée", "agitation géomagnétique indisponible pour le moment."));
    else if (h < 4) L.push(ligne(0, "Traînée", "normale : pas d'orage en cours" + hp + "."));
    else if (h < 5) L.push(ligne(1, "Traînée", "un peu accrue : champ magnétique agité" + hp + "."));
    else if (h < 7) L.push(ligne(2, "Traînée", "accrue : orage en cours" + hp + ". La densité augmente, le satellite descend plus vite et sa position prévue devient moins précise."));
    else L.push(ligne(3, "Traînée", "forte : orage fort" + hp + ". Forte hausse de la densité : surveiller l'orbite et les prévisions de position."));
    // Protons en orbite basse : on n'en parle que s'ils ont un impact, c'est-à-dire pendant un événement (S1 ou
    // plus) et pour une orbite inclinée à plus de 50° (orbites polaires, ISS), qui passe aux hautes latitudes où
    // les protons d'éruption entrent. Une orbite peu inclinée reste protégée par le champ magnétique terrestre.
    const incl = e.orbite.inclinaison;
    if (S !== null && S >= 1 && incl >= 50)
      L.push(ligne(nS, "Protons", `événement en cours (S${S}) : orbite inclinée de ${incl.toFixed(0)}°, exposée aux protons au-dessus des hautes latitudes (erreurs mémoire possibles).`));
  } else {
    if (S === null) L.push(ligne(null, "Protons", "mesure indisponible pour le moment."));
    else L.push(ligne(nS, "Protons", S === 0 ? "calme (S0) : pas de risque particulier d'effets singuliers."
      : `événement en cours (S${S}) : risque d'effets singuliers, voir le détail plus bas.`));
    const nE = niveauFluenceE === "Fort" ? 3 : (niveauFluxE === "Fort" || niveauFluenceE === "Modéré") ? 2 : 0;
    L.push(ligne(nE, "Charge interne", nE === 0 ? "risque faible (électrons de plus de 2 MeV)."
      : nE === 2 ? "risque accru : électrons de plus de 2 MeV élevés, voir le détail plus bas."
      : "risque fort : beaucoup d'électrons reçus ces trois derniers jours, voir le détail plus bas."));
  }
  return `<div class="sat-titre-r">Ce qui le concerne maintenant</div>` + L.join("");
}

// met à jour le bilan de chaque carte quand un niveau change (Hp30, protons, électrons)
function majBilans() {
  document.querySelectorAll("[data-bilan]").forEach((el) => {
    const e = selection.get(el.dataset.bilan);
    if (e) el.innerHTML = bilanSatellite(e);
  });
}

function majCarte(id) {
  const e = selection.get(id);
  const ancien = document.querySelector(`.sat-card[data-id="${CSS.escape(id)}"]`);
  if (window.majCarteDensite) window.majCarteDensite();
  if (!e || !ancien) return;
  ancien.outerHTML = htmlCarte(id, e);
}

function rendreGrille() {
  const grille = document.getElementById("grille-satellites");
  grille.innerHTML = [...selection].map(([id, e]) => htmlCarte(id, e)).join("");
  document.getElementById("etat-vide").hidden = selection.size > 0;
  const n = selection.size;
  document.getElementById("compteur-sat").textContent =
    `${n}/${MAX_SATELLITES} satellite${n > 1 ? "s" : ""} max`;
  document.getElementById("vider-selection").hidden = n === 0;
  document.getElementById("actualiser-selection").hidden = n === 0;
  if (window.majCarteDensite) window.majCarteDensite();
  majSectionGeo();
}

function majSectionGeo() {
  const besoin = [...selection.values()].some(e =>
    e.etat === "ok" && ["MEO", "GEO"].includes(regimeAffiche(e)));
  document.getElementById("section-geo").hidden = !besoin;
}

// Délégation d'événements (une seule fois)
document.getElementById("grille-satellites").addEventListener("click", ev => {
  const retirer = ev.target.closest(".sat-retirer");
  if (retirer) return retirerSatellite(retirer.dataset.id);
  const re = ev.target.closest(".sat-reessayer");
  if (re) chargerSatellite(re.dataset.id);
});
document.getElementById("vider-selection").addEventListener("click", () => {
  selection.clear(); sauverSelection(); rendreGrille();
});
document.getElementById("actualiser-selection").addEventListener("click", actualiserTout);

// Restauration au chargement + rafraîchissement toutes les 10 min
lireSelection().forEach(sat => selection.set(String(sat.noradId), { sat, etat: "chargement" }));
rendreGrille();
[...selection.keys()].forEach(chargerSatellite);
setInterval(actualiserTout, 10 * 60 * 1000);

let niveauP10Courant = null;
let tendanceP10Courante = null;

function majRecoProtons() {
  majBilans();
  if (!niveauP10Courant) return;
  const reco = RECO_PROTONS[niveauP10Courant];
  const phrase = (tendanceP10Courante && niveauP10Courant !== "S0")
    ? RECO_TENDANCE[tendanceP10Courante] : null;
  afficherReco("reco-protons", reco, phrase);
}

let niveauFluxE = "Calme";
let niveauFluenceE = "Calme";

function majRecoElectrons() {
  majBilans();
  const reco = RECO_FLUENCE[niveauFluenceE] && niveauFluenceE === "Fort"
    ? RECO_FLUENCE.Rouge
    : (niveauFluxE === "Fort" ? RECO_ELECTRONS.Fort
       : RECO_FLUENCE[niveauFluenceE] || RECO_ELECTRONS.Calme);
  afficherReco("reco-electrons", reco, null);
}

/* ---------- Carte protons > 10 MeV ---------- */
async function afficherCarteP10() {
  const message = document.getElementById("p10c-message");

  try {
    const derniere = await recupererFlux(URL_PRIMARY_P_1DAY, ">=10 MeV");

    document.getElementById("p10c-valeur").textContent = 
      derniere.flux.toLocaleString("fr-FR", { maximumFractionDigits: 2 });

    const seuil = trouverSeuil(derniere.flux, SEUILS_S);
    niveauP10Courant = seuil.niveau; majRecoProtons();
    const badge = document.getElementById("p10c-badge");
    badge.textContent = seuil.niveau;
    badge.style.background = seuil.couleur;

    const libelle = document.getElementById("p10c-libelle");
    libelle.textContent = seuil.libelle;
    libelle.style.color = seuil.couleur;

    document.getElementById("p10c-date").textContent = formaterDate(derniere.date);
    message.textContent = "Actualisation toutes les 5 minutes.";
  } catch (erreur) {
    console.error("Carte protons > 10 MeV :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
  }
}


function afficherReco(idElement, reco, phraseTendance) {
  const el = document.getElementById(idElement);
  if (!el) return;

  const actions = Array.isArray(reco.actions) ? reco.actions : [reco.actions];

  el.innerHTML =
    `<div class="reco-ligne">
       <span class="etiquette etiquette-impact">Impact</span>
       <p class="reco-texte">${reco.impact}</p>
     </div>` +
    `<div class="reco-ligne">
       <span class="etiquette etiquette-action">Action</span>
       <ul class="reco-texte">${actions.map(a => `<li>${a}</li>`).join("")}</ul>
     </div>` +
    (phraseTendance
      ? `<div class="reco-ligne">
           <span class="etiquette etiquette-tendance">Tendance</span>
           <p class="reco-texte">${phraseTendance}</p>
         </div>`
      : "");
}
/* ---------- Tendance protons ---------- */

function moyenneFenetre(serie, finMs, dureeMs) {
  const v = serie.filter(m => m.date.getTime() > finMs - dureeMs && m.date.getTime() <= finMs);
  if (v.length === 0) return null;
  return v.reduce((s, m) => s + m.flux, 0) / v.length;
}

function calculerTendance(serie) {
  const dernier = serie[serie.length - 1].date.getTime();
  const recente = moyenneFenetre(serie, dernier, 30 * 60 * 1000);
  const ancienne = moyenneFenetre(serie, dernier - 3 * 3600 * 1000, 30 * 60 * 1000);

   //const recente = 10;
   //const ancienne = 1;

  if (recente === null || ancienne === null) return null;

  // Niveau de fond : pas de tendance significative
  if (recente < 1 && ancienne < 1) {
    return { fleche: "&ndash;", couleur: "#5B6875", texte: "Stable", rapport: 1 };
  }

  const rapport = recente / Math.max(ancienne, 0.01);
  if (rapport > 1.5) return { fleche: "&uarr;", couleur: "#d03b3b", texte: "En hausse", rapport };
  if (rapport < 0.67) return { fleche: "&darr;", couleur: "#0ca30c", texte: "En baisse", rapport };
  return { fleche: "&ndash;", couleur: "#5B6875", texte: "Stable", rapport };
}

async function afficherTendanceP10() {
  const message = document.getElementById("p10t-message");
  try {
    const serie = await recupererSerieProtons(URL_PRIMARY_P_1DAY, ">=10 MeV");
    const t = calculerTendance(serie);
    if (!t) throw new Error("Pas assez de données pour calculer une tendance.");

    tendanceP10Courante = t.texte; majRecoProtons();

    const fleche = document.getElementById("p10t-fleche");
    fleche.innerHTML = t.fleche;
    fleche.style.color = t.couleur;

    const texte = document.getElementById("p10t-texte");
    texte.textContent = t.texte;
    texte.style.color = t.couleur;

    document.getElementById("evo-ratio").textContent =
      "x " + t.rapport.toLocaleString("fr-FR", { maximumFractionDigits: 2 });

    message.textContent = "Actualisation toutes les 5 minutes.";
  } catch (erreur) {
    console.error("Tendance protons :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
  }
}

/* ---------- Carte electrons > 2 MeV ---------- */
async function afficherCarteE2() {
  const message = document.getElementById("e2c-message");

  try {
    const derniere = await recupererFlux(URL_PRIMARY_E_1DAY, ">=2 MeV");

    document.getElementById("e2c-valeur").textContent = 
      derniere.flux.toLocaleString("fr-FR", { maximumFractionDigits: 2 });
    
    const seuil = trouverSeuil(derniere.flux, SEUILS_Electrons);
    niveauFluxE = seuil.libelle;
    majRecoElectrons();
    const badge = document.getElementById("e2c-badge");

    badge.style.background = seuil.couleur;

    document.getElementById("e2c-unite").style.color = seuil.couleur_text;

    document.getElementById("e2c-date").textContent = formaterDate(derniere.date);
    message.textContent = "Actualisation toutes les 5 minutes.";
  } catch (erreur) {
    console.error("Carte électrons > 2 MeV :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
  }
}

/* ---------- Carte fluence electrons > 2 MeV ---------- */
async function afficherCarteFluenceE() {
  const message = document.getElementById("fluencec-message");

  try {
    const derniere = await recupererFluenceElectronsMoyenne3j();

    document.getElementById("fluencec-valeur").textContent = 
      formaterScientifique(derniere.somme).toLocaleString("fr-FR", { maximumFractionDigits: 2 });
    
    const seuil = trouverSeuil(derniere.somme, SEUILS_Fluence_E);
    niveauFluenceE = seuil.libelle;
    majRecoElectrons();
    const badge = document.getElementById("fluencec-badge");

    badge.style.background = seuil.couleur;

    document.getElementById("fluencec-unite").style.color = seuil.couleur_text;

    document.getElementById("fluencec-date-debut").textContent = formaterDate(derniere.debut);
    document.getElementById("fluencec-date-fin").textContent = formaterDate(derniere.fin);
    message.textContent = "Actualisation tous les jours.";
  } catch (erreur) {
    console.error("Carte fluence électrons > 2 MeV :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
  }
}

/* =====================================================================
   afficherGraphiqueBarres(config)
   config = {
     conteneur : "id-du-div",
     titre, sousTitre, unite,
     donnees   : [{ date: Date, valeur: Number }, ...]   // triées par date
     seuils    : [{ min, libelle, couleur }, ...]        // du plus haut au plus bas
     echelle   : "lineaire" | "log"
     max       : (optionnel) borne haute de l'axe
     formatValeur : (optionnel) fn(valeur) -> string
     formatDate   : (optionnel) fn(date)   -> string
   }
   ===================================================================== */
function afficherGraphiqueBarres(config) {
  console.log("4. dessin appelé avec :", config);
  const racine = document.getElementById(config.conteneur);
  if (!racine) return;

  const donnees = (config.donnees || []).filter(
    (d) => d.date instanceof Date && Number.isFinite(d.valeur)
  );
  if (donnees.length === 0) {
    racine.innerHTML = '<p class="bg-sous-titre">Aucune donnée disponible.</p>';
    return;
  }

  const seuils = config.seuils || [];
  const log = config.echelle === "log";
  const fmtVal = config.formatValeur || ((v) => String(Math.round(v * 100) / 100));
  const fmtDate = config.formatDate || ((d) =>
    d.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit" }));

  const valeurs = donnees.map((d) => d.valeur);
  const maxAxe = config.max ?? Math.max(...valeurs, ...seuils.map((s) => s.min)) * 1.1;
  const minAxe = log ? Math.max(1, Math.min(...valeurs.filter((v) => v > 0), 1)) : 0;

  const hauteurPct = (v) => {
    if (log) {
      if (v <= minAxe) return 0;
      return ((Math.log10(v) - Math.log10(minAxe)) /
              (Math.log10(maxAxe) - Math.log10(minAxe))) * 100;
    }
    return Math.max(0, Math.min(100, (v / maxAxe) * 100));
  };

  const niveauDe = (v) =>
    seuils.find((s) => v >= s.min) || { libelle: "—", couleur: "var(--muted)" };

  // Structure
  const graduations = (config.graduations || [minAxe, maxAxe])
    .slice().sort((a, b) => b - a)
    .map((g) => `<span>${fmtVal(g)}</span>`)
    .join("");
  const days = (config.days || [minAxe, maxAxe])
    .slice().sort((a, b) => b - a)
    .map((g) => `<span>${fmtVal(g)}</span>`)
    .join("");
  racine.innerHTML = `
    <div class="bg-wrap">
      ${config.titre ? `<p class="bg-titre">${config.titre}</p>` : ""}
      ${config.sousTitre ? `<p class="bg-sous-titre">${config.sousTitre}</p>` : ""}
      <div class="bg-zone">
        <div class="bg-axe-y">${graduations}</div>
        <div class="bg-barres"></div>
      </div>
      <div class="bg-axe-x"></div>
      <div class="bg-legende"></div>
    </div>`;

  const zone = racine.querySelector(".bg-barres");

  // Lignes de seuil
  seuils.forEach((s) => {
    if (s.min <= 0 || s.min > maxAxe) return;
    const ligne = document.createElement("div");
    ligne.className = "bg-seuil";
    ligne.style.bottom = hauteurPct(s.min) + "%";
    ligne.innerHTML = `<span>${fmtVal(s.min)}</span>`;
    zone.appendChild(ligne);
  });

  // Infobulle (une seule, partagée)
  let tip = document.querySelector(".bg-tooltip");
  if (!tip) {
    tip = document.createElement("div");
    tip.className = "bg-tooltip";
    document.body.appendChild(tip);
  }

  // Barres
  donnees.forEach((d) => {
    const n = niveauDe(d.valeur);
    const b = document.createElement("div");
    b.className = "bg-barre";
    b.style.height = Math.max(hauteurPct(d.valeur), 1) + "%";
    b.style.background = n.couleur;

    const texte = () =>
      `${d.date.toLocaleDateString("fr-FR", { day: "2-digit", month: "short"})} ${d.date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", timezone: "UTC" })} UTC<br>` +
      `<b>${fmtVal(d.valeur)}${config.unite ? " " + config.unite : ""}</b>`;

    b.addEventListener("mouseenter", () => { tip.innerHTML = texte(); tip.style.display = "block"; });
    b.addEventListener("mousemove", (e) => {
      tip.style.left = Math.min(e.clientX + 12, window.innerWidth - tip.offsetWidth - 8) + "px";
      tip.style.top = e.clientY - tip.offsetHeight - 10 + "px";
    });
    b.addEventListener("mouseleave", () => { tip.style.display = "none"; });
    zone.appendChild(b);
  });

  // Axe X : un repère à chaque début de jour
  const axeX = racine.querySelector(".bg-axe-x");
  const n = donnees.length;
  let jourPrecedent = null;

  donnees.forEach((d, i) => {
    const cle = d.date.toDateString();
    if (cle === jourPrecedent) return;
    jourPrecedent = cle;

    const repere = document.createElement("span");
    repere.textContent = fmtDate(d.date);
    repere.style.left = (i / n) * 100 + "%";
    axeX.appendChild(repere);
  });

  // Légende (niveaux de couleur)
  racine.querySelector(".bg-legende").innerHTML = [...seuils].reverse()
    .map((s) => `<span><i style="background:${s.couleur}"></i>${s.libelle} (≥ ${fmtVal(s.min)})</span>`)
    .join("");
}


/* =====================================================================
   dessinerCourbe(idConteneur, donnees, config)
   config = {
     titre, sousTitre, unite,
     seuils    : [{ min, libelle, couleur }, ...]        // du plus haut au plus bas
     echelle   : "lineaire" | "log"
     max       : (optionnel) borne haute de l'axe
     formatValeur : (optionnel) fn(valeur) -> string
     formatDate   : (optionnel) fn(date)   -> string
   }
   ===================================================================== */

// (6) Graduations lisibles : pas de 1, 2 ou 5 × 10^n, décimales selon le pas (plus de « 127993.5 » ni de
// « 0.3 / 0.3 / 0.3 »).
function graduationsY(yMin, yMax, nb = 5) {
  const brut = (yMax - yMin) / nb, p = Math.pow(10, Math.floor(Math.log10(brut))), r = brut / p;
  const pas = (r <= 1 ? 1 : r <= 2 ? 2 : r <= 5 ? 5 : 10) * p;
  const dec = Math.max(0, -Math.floor(Math.log10(pas) + 1e-9));
  const vals = [];
  for (let v = Math.ceil(yMin / pas) * pas; v <= yMax + pas * 1e-9; v += pas) vals.push(v);
  return { vals, dec };
}
const DATE_UTC = (d) => d.toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", timeZone: "UTC" });

function dessinerCourbe(idConteneur, donnees, options = {}) {
  const conteneur = document.getElementById(idConteneur);
  if (!conteneur) return;

  const {
    titre = "",
    unite = "",
    couleur = "#3b82f6",
    min = null,              // forcer le minimum de l'axe Y (sinon automatique)
    max = null,              // forcer le maximum (sinon automatique)
    nbGraduationsY = 5,
    decimales = 1,
    seuils = [],             // [{ valeur: 5, couleur: "#ef4444" }]
    formatDate = DATE_UTC,
  } = options;

  // --- Sécurité : on ne trace que des données valides ---
  const points = (donnees || []).filter(
    d => d && Number.isFinite(d.valeur) && d.date instanceof Date && Number.isFinite(d.date.getTime())
  );
  if (points.length < 2) {
    conteneur.textContent = "Pas assez de données valides.";
    return;
  }

  // --- Dimensions ---
  const L = 800, H = 300;
  const marge = { haut: 30, droite: 20, bas: 35, gauche: 50 };
  const largeurUtile = L - marge.gauche - marge.droite;
  const hauteurUtile = H - marge.haut - marge.bas;

  // --- Échelles ---
  const t0 = points[0].date.getTime();
  const t1 = points[points.length - 1].date.getTime();
  const valeurs = points.map(p => p.valeur);
  let yMin = min ?? Math.min(...valeurs);
  let yMax = max ?? Math.max(...valeurs);
  if (yMin === yMax) { yMin -= 1; yMax += 1; }          // évite la division par zéro
  if (min === null && max === null) {                    // petite marge visuelle
    const pad = (yMax - yMin) * 0.05;
    yMin -= pad; yMax += pad;
  }

  const x = (date) => marge.gauche + ((date.getTime() - t0) / (t1 - t0)) * largeurUtile;
  const y = (val)  => marge.haut + (1 - (val - yMin) / (yMax - yMin)) * hauteurUtile;

  // --- Construction du SVG ---
  let svg = `<svg viewBox="0 0 ${L} ${H}" style="width:100%;height:auto;font-family:sans-serif;font-size:11px">`;

  if (titre) {
    svg += `<text x="${L / 2}" y="16" text-anchor="middle" font-size="14" font-weight="bold" fill="currentColor">${titre}</text>`;
  }

  // Grille + graduations Y
  const gy = graduationsY(yMin, yMax, nbGraduationsY);
  for (const v of gy.vals) {
    const py = y(v);
    svg += `<line x1="${marge.gauche}" x2="${L - marge.droite}" y1="${py}" y2="${py}" stroke="#8884" />`;
    svg += `<text x="${marge.gauche - 6}" y="${py + 4}" text-anchor="end" fill="currentColor">${v.toFixed(gy.dec)}</text>`;
  }

  // Graduations X (5 repères)
  for (let i = 0; i <= 4; i++) {
    const d = new Date(t0 + (i / 4) * (t1 - t0));
    const px = x(d);
    svg += `<text x="${px}" y="${H - 10}" text-anchor="middle" fill="currentColor">${formatDate(d)}</text>`;
  }

  // Lignes de seuil
  for (const s of seuils) {
    if (s.valeur < yMin || s.valeur > yMax) continue;
    svg += `<line x1="${marge.gauche}" x2="${L - marge.droite}" y1="${y(s.valeur)}" y2="${y(s.valeur)}" stroke="${s.couleur}" stroke-dasharray="6 4" />`;
  }

  // Courbe
  const chemin = points.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.date).toFixed(2)},${y(p.valeur).toFixed(2)}`).join(" ");
  svg += `<path d="${chemin}" fill="none" stroke="${couleur}" stroke-width="2" />`;

  // Points invisibles pour l'infobulle (sinon trop lourd visuellement)
  for (const p of points) {
    const texte = `${formatDate(p.date)} : ${p.valeur.toFixed(decimales)} ${unite}`.trim();
    svg += `<circle cx="${x(p.date).toFixed(2)}" cy="${y(p.valeur).toFixed(2)}" r="6" fill="${couleur}" fill-opacity="0" stroke="none" class="pt">
              <title>${texte}</title></circle>`;
  }

  svg += `</svg>`;
  conteneur.innerHTML = svg;

  // Point visible au survol
  conteneur.querySelectorAll(".pt").forEach(c => {
    c.addEventListener("mouseenter", () => c.setAttribute("fill-opacity", "1"));
    c.addEventListener("mouseleave", () => c.setAttribute("fill-opacity", "0"));
  });
}

async function afficherGraphHp30() {
  const donnees = await recupererSerieHp30();
  if (donnees.length) { hp30Courant = donnees[donnees.length - 1].valeur; majBilans(); }

  afficherGraphiqueBarres({
    conteneur: "graph-hp30",
    titre: "Indice Hp30 – 24 dernières heures",
    sousTitre: "Source : GFZ Potsdam, relevé par le collecteur du site",
    formatDate: DATE_UTC,
    donnees,
    echelle: "lineaire",
    max: 9,
    graduations: [0, 1, 3, 5, 7, 9],
    formatValeur: (v) => v.toFixed(1),
    seuils: [
      { min: 8, libelle: "Orage extrême (G4-G5)", couleur: "#8b0000" },
      { min: 5, libelle: "Orage (G1)",            couleur: "#fab219" },
      { min: 0, libelle: "Calme",                 couleur: "#9E9E9E" }
    ]
  });
}

async function afficherBz() {
  try {
    const donnees = await recupererBz();
    dessinerCourbe("courbe-bz", donnees, {
      titre: "Bz (nT)",
      unite: "nT",
      couleur: "#10b981",
      seuils: [{ valeur: 0, couleur: "#888" }, { valeur: -10, couleur: "#ef4444" }],
    });
  } catch (e) {
    document.getElementById("courbe-bz").textContent = "Données indisponibles.";
  }
}

async function afficherVent() {
  try {
    const { vitesse, temperature, densite } = await recupererVent();

    dessinerCourbe("courbe-vent-vitesse", vitesse, {
      titre: "Vent solaire : Vitesse",
      unite: "km/s",
      couleur: "#b97e10",
      seuils: [],
    });

    dessinerCourbe("courbe-vent-temperature", temperature, {
      titre: "Vent solaire : Temperature",
      unite: "K",
      couleur: "#1067b9",
      seuils: [],
    });

    dessinerCourbe("courbe-vent-densite", densite, {
      titre: "Vent solaire : Densité",
      unite: "p/cm^3",
      couleur: "#a5b910",
      seuils: [],
    });
  } catch (e) {
    document.getElementById("courbe-vent-vitesse").textContent = "Données indisponibles.";
  }
}

async function afficherDst() {
  try {
    const donnees = await recupererDst();
    dessinerCourbe("courbe-dst", donnees, {
      titre: "DST (nT)",
      unite: "nT",
      couleur: "#d085f3",
      seuils: [{ valeur: -50, couleur: "#888", libelle: "Modérée" }, { valeur: -100, couleur: "#888", libelle: "Intense" }, { valeur: -250, couleur: "#888", libelle: "Extrême" }],
    });
  } catch (e) {
    document.getElementById("courbe-dst").textContent = "Données indisponibles.";
  }
}

function dessiner2Courbe(idConteneur, serieA, serieB, options = {}) {
  const conteneur = document.getElementById(idConteneur);
  if (!conteneur) return;

  const {
    titre = "",
    nomA = "Série A",
    nomB = "Série B",
    couleurA = "#f59e0b",
    couleurB = "#3b82f6",
    uniteA = "",
    uniteB = "",
    min = null,
    max = null,
    nbGraduationsY = 5,
    decimalesA = 1,
    decimalesB = 1,
    marchesA = false,        // true : tracé en escalier (valeur valable sur une période)
    marchesB = false,
    formatDate = DATE_UTC,
  } = options;

  // --- Nettoyage des données ---
  const nettoyer = (donnees) => (donnees || [])
    .filter(d => d && Number.isFinite(d.valeur) && d.date instanceof Date && Number.isFinite(d.date.getTime()))
    .sort((a, b) => a.date - b.date);

  const pointsA = nettoyer(serieA);
  const pointsB = nettoyer(serieB);

  if (pointsA.length + pointsB.length < 2) {
    conteneur.textContent = "Pas assez de données valides.";
    return;
  }

  // --- Dimensions ---
  const L = 800, H = 300;
  const marge = { haut: 45, droite: 20, bas: 35, gauche: 50 };
  const largeurUtile = L - marge.gauche - marge.droite;
  const hauteurUtile = H - marge.haut - marge.bas;

  // --- Échelle X commune aux deux séries ---
  const tous = [...pointsA, ...pointsB];
  let t0 = Math.min(...tous.map(p => p.date.getTime()));
  let t1 = Math.max(...tous.map(p => p.date.getTime()));
  if (t0 === t1) { t0 -= 3600000; t1 += 3600000; }

  // --- Échelle Y commune ---
  const valeurs = tous.map(p => p.valeur);
  let yMin = min ?? Math.min(...valeurs);
  let yMax = max ?? Math.max(...valeurs);
  if (yMin === yMax) { yMin -= 1; yMax += 1; }
  if (min === null && max === null) {
    const pad = (yMax - yMin) * 0.05;
    yMin -= pad; yMax += pad;
  }

  const x = (date) => marge.gauche + ((date.getTime() - t0) / (t1 - t0)) * largeurUtile;
  const y = (val)  => marge.haut + (1 - (val - yMin) / (yMax - yMin)) * hauteurUtile;

  // --- SVG ---
  let svg = `<svg viewBox="0 0 ${L} ${H}" style="width:100%;height:auto;font-family:sans-serif;font-size:11px">`;

  if (titre) {
    svg += `<text x="${L / 2}" y="16" text-anchor="middle" font-size="14" font-weight="bold" fill="currentColor">${titre}</text>`;
  }

  // Légende
  svg += `<line x1="${marge.gauche}" x2="${marge.gauche + 18}" y1="32" y2="32" stroke="${couleurA}" stroke-width="3" />`;
  svg += `<text x="${marge.gauche + 23}" y="36" fill="currentColor">${nomA}</text>`;
  const decalageB = marge.gauche + 23 + nomA.length * 6.5 + 20;
  svg += `<line x1="${decalageB}" x2="${decalageB + 18}" y1="32" y2="32" stroke="${couleurB}" stroke-width="3" />`;
  svg += `<text x="${decalageB + 23}" y="36" fill="currentColor">${nomB}</text>`;

  // Grille + graduations Y
  const gy = graduationsY(yMin, yMax, nbGraduationsY);
  for (const v of gy.vals) {
    const py = y(v);
    svg += `<line x1="${marge.gauche}" x2="${L - marge.droite}" y1="${py}" y2="${py}" stroke="#8884" />`;
    svg += `<text x="${marge.gauche - 6}" y="${py + 4}" text-anchor="end" fill="currentColor">${v.toFixed(gy.dec)}</text>`;
  }

  // Graduations X
  for (let i = 0; i <= 4; i++) {
    const d = new Date(t0 + (i / 4) * (t1 - t0));
    svg += `<text x="${x(d)}" y="${H - 10}" text-anchor="middle" fill="currentColor">${formatDate(d)}</text>`;
  }

  // Tracé d'une série (ligne ou escalier)
  const tracer = (points, couleur, marches) => {
    if (points.length === 0) return "";
    let chemin = "";
    points.forEach((p, i) => {
      const px = x(p.date).toFixed(2);
      const py = y(p.valeur).toFixed(2);
      if (i === 0) {
        chemin += `M${px},${py}`;
      } else if (marches) {
        const pyPrec = y(points[i - 1].valeur).toFixed(2);
        chemin += ` L${px},${pyPrec} L${px},${py}`;
      } else {
        chemin += ` L${px},${py}`;
      }
    });
    return `<path d="${chemin}" fill="none" stroke="${couleur}" stroke-width="2" />`;
  };

  svg += tracer(pointsA, couleurA, marchesA);
  svg += tracer(pointsB, couleurB, marchesB);

  // Points avec infobulle (visibles si la série est clairsemée)
  const pointsInfobulle = (points, couleur, nom, unite, decimales) => {
    const clairseme = points.length <= 60;
    return points.map(p => {
      const texte = `${nom} – ${formatDate(p.date)} : ${p.valeur.toFixed(decimales)} ${unite}`.trim();
      return `<circle cx="${x(p.date).toFixed(2)}" cy="${y(p.valeur).toFixed(2)}"
                r="${clairseme ? 3.5 : 6}" fill="${couleur}" fill-opacity="${clairseme ? 1 : 0}"
                stroke="none" class="pt" data-visible="${clairseme ? 1 : 0}">
                <title>${texte}</title></circle>`;
    }).join("");
  };

  svg += pointsInfobulle(pointsA, couleurA, nomA, uniteA, decimalesA);
  svg += pointsInfobulle(pointsB, couleurB, nomB, uniteB, decimalesB);

  svg += `</svg>`;
  conteneur.innerHTML = svg;

  // Survol
  conteneur.querySelectorAll(".pt").forEach(c => {
    const visible = c.dataset.visible === "1";
    c.addEventListener("mouseenter", () => {
      c.setAttribute("fill-opacity", "1");
      c.setAttribute("r", "6");
    });
    c.addEventListener("mouseleave", () => {
      c.setAttribute("fill-opacity", visible ? "1" : "0");
      c.setAttribute("r", visible ? "3.5" : "6");
    });
  });
}

async function afficherf107() {
  try {
    const { fluxMesures, moyenneMesures } = await recupererf107();

    /*dessinerCourbe("courbe-f107", fluxMesures, {
      titre: "Flux F10.7",
      unite: "sfu",
      couleur: "#d085f3",
      seuils: [],
    });*/

    dessiner2Courbe("courbe-f107", fluxMesures, moyenneMesures, {
      titre: "Flux F10.7",
      nomA: "Flux quoitidien",
      nomB: "Flux moyenné sur 90 jours",
      couleurA: "#f59e0b",
      couleurB: "#3b82f6",
      decimalesA: 1,
      decimalesB: 1,
      min: 0,
      marchesB: true       // la valeur journalière est tracée en escalier
    });
  } catch (e) {
    document.getElementById("courbe-f107").textContent = "Données indisponibles.";
  }
}


async function afficherP_3Days() {
  try {
    const donnees = await recupererP_3Days();
    dessinerCourbe("courbe-p3days", donnees, {
      titre: "Flux de protons énergétiques / SEP",
      unite: "pfu",
      couleur: "#a5b910",
      seuils: [{ valeur: 10, couleur: "#888", libelle: "Mineur" }, { valeur: 100, couleur: "#888", libelle: "Modéré" }, { valeur: 1000, couleur: "#888", libelle: "Fort" }, { valeur: 10000, couleur: "#888", libelle: "Sévère" }, { valeur: 100000, couleur: "#888", libelle: "Extrême" }],
    });
  } catch (e) {
    document.getElementById("courbe-p3days").textContent = "Données indisponibles.";
    console.error("afficherP_3Days :", e);
  }
}

async function afficherE_3Days() {
  try {
    const donnees = await recupererE_3Days();
    dessinerCourbe("courbe-e3days", donnees, {
      titre: "Flux d'électrons énergétiques",
      unite: "pfu",
      couleur: "#10b981",
      seuils: [],
    });
  } catch (e) {
    document.getElementById("courbe-e3days").textContent = "Données indisponibles.";
    console.error("afficherE_3Days :", e);
  }
}


/* ---------- Lancement ---------- */
afficherCarteP10();
setInterval(afficherCarteP10, 5 * 60 * 1000);

afficherTendanceP10();
setInterval(afficherTendanceP10, 5 * 60 * 1000);

afficherCarteE2();
setInterval(afficherCarteE2, 5 * 60 * 1000);

afficherCarteFluenceE();
setInterval(afficherCarteFluenceE, 24 * 60 * 60 * 1000);

afficherGraphHp30();
setInterval(afficherGraphHp30, 10 * 60 * 1000);

afficherBz();
setInterval(afficherBz, 5 * 60 * 1000);

afficherVent();
setInterval(afficherVent, 5 * 60 * 1000);

afficherDst();
setInterval(afficherDst, 60 * 60 * 1000);

afficherf107();
setInterval(afficherf107, 24 * 60 * 60 * 1000);

afficherP_3Days();
setInterval(afficherP_3Days, 10 * 60 * 1000);

afficherE_3Days();
setInterval(afficherE_3Days, 10 * 60 * 1000);