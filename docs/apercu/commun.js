/* Menu des quatre parties, commun aux trois pages (aperçu).

   Une page déclare ses parties avec des blocs <div data-partie="maintenant|previsions|historique|comprendre">
   et un menu <nav class="parties"> contenant des boutons data-p du même nom. Ce script affiche la partie
   choisie, met à jour l'adresse (#previsions, …) et prévient la page par window.surPartie(nom) si elle
   veut réagir (la page CIG change de mode, par exemple).

   La page Télécoms garde ses propres onglets : ici on ne fait que traduire l'adresse (#previsions ouvre
   son onglet « prevision »), pour que les liens d'une page à l'autre arrivent au bon endroit. */
(function () {
  var NOMS = ["maintenant", "previsions", "historique", "comprendre"];
  var TELECOM = { maintenant: "carte", previsions: "prevision", historique: "historique", comprendre: "exigences" };

  function ouvrir(nom, depuisAdresse) {
    if (NOMS.indexOf(nom) < 0) nom = "maintenant";

    // page Télécoms : on clique son propre onglet
    var onglet = document.querySelector('[data-tab="' + TELECOM[nom] + '"]');
    if (onglet && !document.querySelector("[data-partie]")) { onglet.click(); return; }

    document.querySelectorAll("[data-partie]").forEach(function (b) {
      b.hidden = b.getAttribute("data-partie").split(" ").indexOf(nom) < 0;
    });
    document.querySelectorAll(".parties [data-p]").forEach(function (b) {
      b.setAttribute("aria-selected", String(b.getAttribute("data-p") === nom));
    });
    document.body.setAttribute("data-partie-ouverte", nom);   // pour les règles propres à une page
    if (!depuisAdresse) { try { history.replaceState(null, "", "#" + nom); } catch (e) {} }
    if (typeof window.surPartie === "function") window.surPartie(nom);
    // les graphiques qui se dimensionnent sur leur conteneur doivent se redessiner une fois visibles
    window.dispatchEvent(new Event("resize"));
  }

  document.querySelectorAll(".parties [data-p]").forEach(function (b) {
    b.addEventListener("click", function () {
      ouvrir(b.getAttribute("data-p"));
      var nav = b.closest(".parties");
      if (nav.getBoundingClientRect().top < 0 || window.scrollY > nav.offsetTop) window.scrollTo(0, nav.offsetTop);
    });
  });
  // Profil commun (« Je suis » de l'en-tête du site) : grand public ou professionnel (pro).
  // Les blocs marqués data-aud="pro" sont cachés au grand public, ceux marqués data-aud="pub" aux professionnels.
  // Les anciens profils « prévisionniste » et « exploitant » (pre, exp) valent désormais « pro ».
  // Une page peut fournir sa propre fonction choisirProfil (la page CIG le fait) ; sinon celle-ci suffit.
  var PROFILS = ["pub", "pro"];
  if (typeof window.choisirProfil !== "function") {
    window.choisirProfil = function (a) {
      if (a === "pre" || a === "exp") a = "pro";
      if (PROFILS.indexOf(a) < 0) a = "pub";
      document.body.setAttribute("data-aud", a);
      try { localStorage.setItem("veille-aud", a); } catch (e) {}
      // pas de redessin si la page est cachée (onglet non affiché) : ses graphiques ont une largeur nulle
      if (document.documentElement.clientWidth > 0) window.dispatchEvent(new Event("resize"));
    };
    var lu = "pub";
    try { lu = localStorage.getItem("veille-aud") || "pub"; } catch (e) {}
    window.choisirProfil(lu);
  }

  window.addEventListener("hashchange", function () { ouvrir(location.hash.slice(1), true); });
  window.ouvrirPartie = ouvrir;
  // au chargement : la partie demandée dans l'adresse, sinon « Maintenant »
  var demande = location.hash.slice(1);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { ouvrir(demande, true); });
  else ouvrir(demande, true);
})();
