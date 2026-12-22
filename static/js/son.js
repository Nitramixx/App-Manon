/* Le son de la page face à la musique de fond (static/js/cadre.js).
 *
 * À charger AVANT voix.js, dans chaque page et chaque jeu.
 * - ManonSon.silence() : vrai si la musique joue. Un bruitage ou une félicitation
 *   se tait alors ; il revient tout seul dès que la musique est en pause.
 * - ManonSon.voix() : baisse la musique le temps d'une phrase, et rend la fonction
 *   qui la remonte.
 * - <html data-musique="pause"> : la musique attend que Manon quitte la page.
 * - Une vidéo ou un audio de la page met aussi la musique en attente ;
 *   avec data-son="voix", il la baisse seulement.
 * Page ouverte sans le cadre : tout se tait côté musique, rien d'autre ne change.
 */
(function () {
  if (window.ManonSon) return;

  var cadre = null;
  try { if (window.parent !== window) cadre = window.parent.ManonMusique || null; } catch (e) {}

  function silence() {
    return !!cadre && cadre.joue();
  }

  function voix() {
    if (!cadre) return function () {};
    var fini = false;
    cadre.baisser();
    return function () {
      if (fini) return;
      fini = true;
      cadre.remonter();
    };
  }

  window.ManonSon = { cadre: cadre, silence: silence, voix: voix };
  if (!cadre) return;

  var mode = document.documentElement.getAttribute("data-musique") || "";
  cadre.pageArrive(mode);
  window.addEventListener("pagehide", function () { cadre.pagePart(); });
  if (mode === "lecteur") return; // la page Musique gère elle-même son passage de relais

  // « playing » et « pause » ne remontent pas, d'où la phase de capture.
  var remonter = null;
  function rendre() {
    if (remonter) remonter();
    remonter = null;
  }
  document.addEventListener("playing", function (ev) {
    var el = ev.target;
    if (!(el instanceof HTMLMediaElement) || el.muted) return;
    if (el.getAttribute("data-son") !== "voix") { cadre.suspendre(); return; }
    rendre();
    remonter = voix();
  }, true);
  ["pause", "ended"].forEach(function (type) {
    document.addEventListener(type, function (ev) {
      if (ev.target instanceof HTMLMediaElement && ev.target.getAttribute("data-son") === "voix") rendre();
    }, true);
  });

  // Vers Musique pendant qu'un titre joue : on retrouve ce titre, pas un autre au hasard.
  document.addEventListener("click", function (ev) {
    var lien = ev.target.closest && ev.target.closest('a[href="/music"]');
    var page = lien && cadre.page();
    if (page) lien.href = page;
  }, true);
})();
