// ===== URLs =====
const API_BASE_URL = "https://outil-satellites-api.onrender.com";

const URL_PRIMARY_P_1DAY =
  "https://services.swpc.noaa.gov/json/goes/primary/integral-protons-1-day.json";

const URL_PRIMARY_E_1DAY = 
  "https://services.swpc.noaa.gov/json/goes/primary/integral-electrons-1-day.json";

const URL_ELECTRON_FLUENCE_7J =
  "https://services.swpc.noaa.gov/json/goes/primary/integral-electron-fluence-7-day.json";

const URL_HP30 = "https://kp.gfz-potsdam.de/app/json/";

const URL_BZ = "https://services.swpc.noaa.gov/json/rtsw/rtsw_mag_1m.json";

const URL_VENT = "https://services.swpc.noaa.gov/json/rtsw/rtsw_wind_1m.json";

const URL_DST = "https://services.swpc.noaa.gov/json/geospace/geospace_dst_7_day.json";

const URL_F107 = "https://services.swpc.noaa.gov/json/f107_cm_flux.json";

const URL_PRIMARY_P_3DAYS = 
  "https://services.swpc.noaa.gov/json/goes/primary/integral-protons-3-day.json";

const URL_PRIMARY_E_3DAYS = 
  "https://services.swpc.noaa.gov/json/goes/primary/integral-electrons-3-day.json";



// ===== Outils communs =====
async function telechargerJSON(url) {
    const reponse = await fetch(url, {
        cache: "no-store",
        signal: AbortSignal.timeout(15000)
    });

    if (!reponse.ok) {
        throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);
    }

    const donnees = await reponse.json();
    // Visible dans la console du navigateur (F12).
    console.log("JSON reçu de NOAA :", donnees);

    if (!Array.isArray(donnees) || donnees.length === 0) {
        throw new Error("Format NOAA inattendu ou données vides.");
    }

    return donnees;
}

function lireDate(brute) {
  let dateISO = String(brute ?? "").trim().replace(" ", "T");
  if (dateISO && !/(Z|[+-]\d{2}:?\d{2})$/i.test(dateISO)) {
    dateISO += "Z";
  }
  return new Date(dateISO);
}

function formaterScientifique(valeur, chiffres = 1) {
  if (!Number.isFinite(valeur) || valeur <= 0) return "—";

  const exposant = Math.floor(Math.log10(valeur));
  const mantisse = valeur / Math.pow(10, exposant);

  // Exposants en caractères supérieurs
  const sup = { "-": "⁻", 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴",
                5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹" };
  const exposantSup = String(exposant).split("").map((c) => sup[c]).join("");

  return `${mantisse.toFixed(chiffres).replace(".", ",")} × 10${exposantSup}`;
}

// ===== Protons : retourne la dernière mesure pour une énergie donnée =====
async function recupererFlux(url, energie) {
  const donnees = await telechargerJSON(url);

  const mesures = donnees.map(ligne => ({
    flux: Number(ligne.flux),
    energy: ligne.energy,
    date: lireDate(ligne.time_tag)
  })).filter(m =>
    m.energy === energie &&
    Number.isFinite(m.flux) &&
    m.flux >= 0 &&
    Number.isFinite(m.date.getTime())
  );

  mesures.sort((a, b) => a.date - b.date);

  const derniere = mesures[mesures.length - 1];
  if (!derniere) {
    throw new Error(`Aucune mesure valide pour ${energie}.`);
  }

  return derniere; // { flux, energy, date }
}

// Tendance protons > 10 MeV
async function recupererSerieProtons(url, energie) {
  const reponse = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(15000) });
  if (!reponse.ok) throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);
  const donnees = await reponse.json();

  return donnees
    .filter(l => l.energy === energie)
    .map(l => {
      let d = String(l.time_tag ?? "").trim().replace(" ", "T");
      if (d && !/(Z|[+-]\d{2}:?\d{2})$/i.test(d)) d += "Z";
      return { flux: Number(l.flux), date: new Date(d) };
    })
    .filter(m => Number.isFinite(m.flux) && m.flux >= 0 && Number.isFinite(m.date.getTime()))
    .sort((a, b) => a.date - b.date);
}


// ===== Electrons : retourne la dernière mesure pour une énergie donnée =====
// Meme fonction que pour les protons : recupererFlux(url, energie)

/**
 * Fluence moyenne d'électrons sur les 3 derniers jours disponibles.
 * Le fichier contient une valeur par jour (cumul sur 24 h, à minuit UTC).
 */
async function recupererFluenceElectronsMoyenne3j(energie = ">=2 MeV") {
  const reponse = await fetch(URL_ELECTRON_FLUENCE_7J, {
    cache: "no-store",
    signal: AbortSignal.timeout(15000)
  });
  if (!reponse.ok) throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);

  const donnees = await reponse.json();

  // Mesures valides du canal voulu, triées par date
  const mesures = donnees
    .filter((d) => d.energy === energie)
    .map((d) => ({ date: new Date(d.time_tag), valeur: Number(d.fluence) }))
    .filter((m) => !isNaN(m.date) && Number.isFinite(m.valeur) && m.valeur >= 0)
    .sort((a, b) => a.date - b.date);

  if (mesures.length === 0) {
    throw new Error("Aucune mesure pour le canal " + energie);
  }

  // Les 3 derniers jours disponibles
  const derniers = mesures.slice(-3);
  const somme = derniers.reduce((acc, m) => acc + m.valeur, 0);

  return {
    somme: somme,
    nbJours: derniers.length,
    debut: derniers[0].date,
    fin: derniers[derniers.length - 1].date
  };
}

// Indice Hp30 GFZ Potsdam
async function recuperer30() {
  console.log("1. fonction appelée");
  try {
    console.log("1b. avant fetch");
    const reponse = await fetch(`${API_BASE_URL}/hp30?heures=120`);
    console.log("1c. réponse reçue, statut :", reponse.status, "ok :", reponse.ok);
    if (!reponse.ok) throw new Error("Hp30 indisponible : HTTP " + reponse.status);
    const brut = await reponse.json();
    console.log("2. données reçues :", brut);

    return brut.datetime.map((t, i) => ({
      date: new Date(t),
      valeur: Number(brut.Hp30[i])
    })).filter((p) => Number.isFinite(p.valeur));
  } catch (e) {
    console.error("ERREUR dans recupererSerieHp30 :", e);
    throw e;
  }
}

// Indice Bz Noaa
async function recupererBz() {
  const message = document.getElementById("bz-message");

  try {
    const reponse = await fetch(URL_BZ, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000)
    });

    if (!reponse.ok) {
      throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);
    }

    const donnees = await reponse.json();

    // Visible dans la console du navigateur (F12).
    console.log("JSON Bz reçu de NOAA :", donnees);

    if (!Array.isArray(donnees) || donnees.length === 0) {
      throw new Error("Format NOAA inattendu ou données vides.");
    }

    let lignes;

    if (Array.isArray(donnees[0])) {
      // Format : tableau d'en-têtes suivi des mesures.
      const [entetes, ...valeurs] = donnees;

      lignes = valeurs.map(ligne =>
        Object.fromEntries(
          entetes.map((nom, i) => [nom, ligne[i]])
        )
      );
    } else {
      // Format : chaque mesure est déjà un objet.
      lignes = donnees;
    }

    const mesures = lignes.map(ligne => {
      // Accepte les variantes de nommage des champs.
      const bzBrut = ligne.bz_gsm;
      const dateBrute = ligne.time_tag;

      const bz =
        bzBrut == null || String(bzBrut).trim() === ""
          ? NaN
          : Number(bzBrut);

      let dateISO = String(dateBrute ?? "").trim().replace(" ", "T");

      // Les dates de ce produit NOAA sont en UTC.
      if (dateISO && !/(Z|[+-]\d{2}:?\d{2})$/i.test(dateISO)) {
        dateISO += "Z";
      }

      return { valeur: bz, date: new Date(dateISO) };
    }).filter(m => Number.isFinite(m.valeur) && Number.isFinite(m.date.getTime()));

    mesures.sort((a, b) => a.date.getTime() - b.date.getTime());

    return moyenneParTranche(mesures, 5);

  } catch (erreur) {
    console.error("Récupération Bz :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
    throw erreur;   // <- permet à afficherBz de réagir
  }
}

// Regroupe les mesures par tranches de N minutes (alignées sur l'heure UTC)
// et renvoie la moyenne de chaque tranche.
function moyenneParTranche(mesures, minutes) {
  const tailleMs = minutes * 60 * 1000;
  const tranches = new Map();

  for (const m of mesures) {
    const debut = Math.floor(m.date.getTime() / tailleMs) * tailleMs;
    if (!tranches.has(debut)) tranches.set(debut, []);
    tranches.get(debut).push(m.valeur);
  }

  return [...tranches.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([debut, valeurs]) => ({
      date: new Date(debut),
      valeur: valeurs.reduce((s, v) => s + v, 0) / valeurs.length
    }));
}


// Vitesse vent solaire et densité Noaa
async function recupererVent() {
  const message = document.getElementById("vent-message");

  try {
    const reponse = await fetch(URL_VENT, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000)
    });

    if (!reponse.ok) {
      throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);
    }

    const donnees = await reponse.json();

    // Visible dans la console du navigateur (F12).
    console.log("JSON Vent reçu de NOAA :", donnees);

    if (!Array.isArray(donnees) || donnees.length === 0) {
      throw new Error("Format NOAA inattendu ou données vides.");
    }

    let lignes;

    if (Array.isArray(donnees[0])) {
      // Format : tableau d'en-têtes suivi des mesures.
      const [entetes, ...valeurs] = donnees;

      lignes = valeurs.map(ligne =>
        Object.fromEntries(
          entetes.map((nom, i) => [nom, ligne[i]])
        )
      );
    } else {
      // Format : chaque mesure est déjà un objet.
      lignes = donnees;
    }

    const mesures = lignes.map(ligne => {
      // Accepte les variantes de nommage des champs.
      const speedBrut = ligne.proton_speed;
      const densiteBrute = ligne.proton_density;
      const tempBrute = ligne.proton_temperature;
      const dateBrute = ligne.time_tag;

      const speed =
        speedBrut == null || String(speedBrut).trim() === ""
          ? NaN
          : Number(speedBrut);
        
      const temp =
        tempBrute == null || String(tempBrute).trim() === ""
          ? NaN
          : Number(tempBrute);

      const density =
        densiteBrute == null || String(densiteBrute).trim() === ""
          ? NaN
          : Number(densiteBrute);

      let dateISO = String(dateBrute ?? "").trim().replace(" ", "T");

      // Les dates de ce produit NOAA sont en UTC.
      if (dateISO && !/(Z|[+-]\d{2}:?\d{2})$/i.test(dateISO)) {
        dateISO += "Z";
      }

      return { vitesse: speed, temperature: temp, densite: density, date: new Date(dateISO) };
    }).filter(m => Number.isFinite(m.date.getTime()));

    mesures.sort((a, b) => a.date.getTime() - b.date.getTime());

    const moyenner = champ => moyenneParTranche(mesures.map(m => ({ valeur: m[champ], date: m.date })).filter(m => Number.isFinite(m.valeur)),5);

    const vitesse = moyenner("vitesse");
    const temperature = moyenner("temperature");
    const densite = moyenner("densite");

    return { vitesse, temperature, densite };

  } catch (erreur) {
    console.error("Récupération Vent :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
    throw erreur;   // <- permet à afficherVent de réagir
  }
}

// Indice DST Noaa
async function recupererDst() {
  const message = document.getElementById("dst-message");

  try {
    const reponse = await fetch(URL_DST, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000)
    });

    if (!reponse.ok) {
      throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);
    }

    const donnees = await reponse.json();

    // Visible dans la console du navigateur (F12).
    console.log("JSON DST reçu de NOAA :", donnees);

    if (!Array.isArray(donnees) || donnees.length === 0) {
      throw new Error("Format NOAA inattendu ou données vides.");
    }

    let lignes;

    if (Array.isArray(donnees[0])) {
      // Format : tableau d'en-têtes suivi des mesures.
      const [entetes, ...valeurs] = donnees;

      lignes = valeurs.map(ligne =>
        Object.fromEntries(
          entetes.map((nom, i) => [nom, ligne[i]])
        )
      );
    } else {
      // Format : chaque mesure est déjà un objet.
      lignes = donnees;
    }

    const mesures = lignes.map(ligne => {
      // Accepte les variantes de nommage des champs.
      const dstBrut = ligne.dst;
      const dateBrute = ligne.time_tag;

      const dst =
        dstBrut == null || String(dstBrut).trim() === ""
          ? NaN
          : Number(dstBrut);

      let dateISO = String(dateBrute ?? "").trim().replace(" ", "T");

      // Les dates de ce produit NOAA sont en UTC.
      if (dateISO && !/(Z|[+-]\d{2}:?\d{2})$/i.test(dateISO)) {
        dateISO += "Z";
      }

      return { valeur: dst, date: new Date(dateISO) };
    }).filter(m => Number.isFinite(m.valeur) && Number.isFinite(m.date.getTime()));

    mesures.sort((a, b) => a.date.getTime() - b.date.getTime());

    return moyenneParTranche(mesures, 60);

  } catch (erreur) {
    console.error("Récupération DST :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
    throw erreur;   // <- permet à afficherDst de réagir
  }
}


// Flux F10.7 Noaa
async function recupererf107() {
  const message = document.getElementById("f107-message");

  try {
    const reponse = await fetch(URL_F107, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000)
    });

    if (!reponse.ok) {
      throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);
    }

    const donnees = await reponse.json();

    // Visible dans la console du navigateur (Opera : CTRL + SHIFT + I).
    console.log("JSON F10.7 reçu de NOAA :", donnees);

    if (!Array.isArray(donnees) || donnees.length === 0) {
      throw new Error("Format NOAA inattendu ou données vides.");
    }

    let lignes;

    if (Array.isArray(donnees[0])) {
      // Format : tableau d'en-têtes suivi des mesures.
      const [entetes, ...valeurs] = donnees;

      lignes = valeurs.map(ligne =>
        Object.fromEntries(
          entetes.map((nom, i) => [nom, ligne[i]])
        )
      );
    } else {
      // Format : chaque mesure est déjà un objet.
      lignes = donnees;
    }

    const fluxMesures = [];
    const moyenneMesures = [];

    for (const ligne of lignes) {
      const dateBrute = ligne.time_tag;
      let dateISO = String(dateBrute ?? "").trim().replace(" ", "T");

      // Les dates de ce produit NOAA sont en UTC.
      if (dateISO && !/(Z|[+-]\d{2}:?\d{2})$/i.test(dateISO)) {
        dateISO += "Z";
      }

      const date = new Date(dateISO);

      // On ignore la ligne si sa date est invalide.
      if (!Number.isFinite(date.getTime())) continue;

      const fluxBrut = ligne.flux;
      const flux =
        fluxBrut == null || String(fluxBrut).trim() === ""
          ? NaN
          : Number(fluxBrut);

      if (Number.isFinite(flux)) {
        fluxMesures.push({ date, valeur: flux });
      }

      const meanBrut = ligne.ninety_day_mean;
      const ninetyDayMean =
        meanBrut == null || String(meanBrut).trim() === ""
          ? NaN
          : Number(meanBrut);

      if (Number.isFinite(ninetyDayMean)) {
        moyenneMesures.push({ date, valeur: ninetyDayMean });
      }
    }

    fluxMesures.sort((a, b) => a.date.getTime() - b.date.getTime());
    moyenneMesures.sort((a, b) => a.date.getTime() - b.date.getTime());

    return { fluxMesures, moyenneMesures };

  } catch (erreur) {
    console.error("Récupération F10.7 :", erreur);
    if (message) {
      message.textContent = "Actualisation impossible. " + erreur.message;
    }
    throw erreur; // Permet à afficherf107 de réagir.
  }
}


// Protons énergétiques / SEP Noaa
async function recupererP_3Days() {
  const message = document.getElementById("p3days-message");

  try {
    const reponse = await fetch(URL_PRIMARY_P_3DAYS, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000)
    });

    if (!reponse.ok) {
      throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);
    }

    const donnees = await reponse.json();

    // Visible dans la console du navigateur (F12).
    console.log("JSON Protons 3 jours reçu de NOAA :", donnees);

    if (!Array.isArray(donnees) || donnees.length === 0) {
      throw new Error("Format NOAA inattendu ou données vides.");
    }

    let lignes;

    if (Array.isArray(donnees[0])) {
      // Format : tableau d'en-têtes suivi des mesures.
      const [entetes, ...valeurs] = donnees;

      lignes = valeurs.map(ligne =>
        Object.fromEntries(
          entetes.map((nom, i) => [nom, ligne[i]])
        )
      );
    } else {
      // Format : chaque mesure est déjà un objet.
      lignes = donnees;
    }

    console.log("Énergies présentes :", [...new Set(lignes.map(l => l.energy))]);

    const mesures = lignes.map(ligne => {
      // Accepte les variantes de nommage des champs.
      const fluxBrut = ligne.flux;
      const dateBrute = ligne.time_tag;
      const energy = ligne.energy;

      const flux =
        fluxBrut == null || String(fluxBrut).trim() === ""
          ? NaN
          : Number(fluxBrut);

      let dateISO = String(dateBrute ?? "").trim().replace(" ", "T");

      // Les dates de ce produit NOAA sont en UTC.
      if (dateISO && !/(Z|[+-]\d{2}:?\d{2})$/i.test(dateISO)) {
        dateISO += "Z";
      }

      return { valeur: flux, date: new Date(dateISO), energy: energy };
    }).filter(m => Number.isFinite(m.valeur) && m.energy == ">=10 MeV" && Number.isFinite(m.date.getTime()));

    mesures.sort((a, b) => a.date.getTime() - b.date.getTime()); 
    
    return moyenneParTranche(mesures, 10);

  } catch (erreur) {
    console.error("Récupération Protons 3 jours :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
    throw erreur;   // <- permet à afficherP_3Days de réagir
  }
}


// Electrons énergétiques NOAA
async function recupererE_3Days() {
  const message = document.getElementById("e3days-message");

  try {
    const reponse = await fetch(URL_PRIMARY_E_3DAYS, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000)
    });

    if (!reponse.ok) {
      throw new Error(`Erreur NOAA : HTTP ${reponse.status}`);
    }

    const donnees = await reponse.json();

    // Visible dans la console du navigateur (F12).
    console.log("JSON Electrons 3 jours reçu de NOAA :", donnees);

    if (!Array.isArray(donnees) || donnees.length === 0) {
      throw new Error("Format NOAA inattendu ou données vides.");
    }

    let lignes;

    if (Array.isArray(donnees[0])) {
      // Format : tableau d'en-têtes suivi des mesures.
      const [entetes, ...valeurs] = donnees;

      lignes = valeurs.map(ligne =>
        Object.fromEntries(
          entetes.map((nom, i) => [nom, ligne[i]])
        )
      );
    } else {
      // Format : chaque mesure est déjà un objet.
      lignes = donnees;
    }

    const mesures = lignes.map(ligne => {
      // Accepte les variantes de nommage des champs.
      const fluxBrut = ligne.flux;
      const dateBrute = ligne.time_tag;

      const flux =
        fluxBrut == null || String(fluxBrut).trim() === ""
          ? NaN
          : Number(fluxBrut);

      let dateISO = String(dateBrute ?? "").trim().replace(" ", "T");

      // Les dates de ce produit NOAA sont en UTC.
      if (dateISO && !/(Z|[+-]\d{2}:?\d{2})$/i.test(dateISO)) {
        dateISO += "Z";
      }

      return { valeur: flux, date: new Date(dateISO) };
    }).filter(m => Number.isFinite(m.valeur) && Number.isFinite(m.date.getTime()));

    mesures.sort((a, b) => a.date.getTime() - b.date.getTime()); 
    
    return moyenneParTranche(mesures, 10);

  } catch (erreur) {
    console.error("Récupération Electrons 3 jours :", erreur);
    if (message) message.textContent = "Actualisation impossible. " + erreur.message;
    throw erreur;   // <- permet à afficherE_3Days de réagir
  }
}