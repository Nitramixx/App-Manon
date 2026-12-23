/* Une photo, une vidéo ou un vocal d'un proche attend Manon : son visage arrive dans une bulle, avec une
 * enveloppe, et reste là jusqu'à ce qu'elle la touche. Accueil et Ma famille.
 * La voix l'annonce une fois par lettre (« Mamie t'a envoyé une photo ! »).
 */
(function () {
  var REGARDER_MS = 20 * 1000;
  var montree = null;   // identifiant de la lettre affichée
  var bulle = null;

  function dejaDite(id) {
    try {
      if (sessionStorage.getItem("manon_lettre") === String(id)) return true;
      sessionStorage.setItem("manon_lettre", String(id));
    } catch (e) {}
    return false;
  }

  function annoncer(lettre) {
    var v = window.ManonVoix;
    if (!v || dejaDite(lettre.id)) return;
    v.entree.then(function () { if (montree === lettre.id) v.play(lettre.voix); });
  }

  function montrer(lettre) {
    if (bulle) bulle.remove();
    montree = lettre.id;
    bulle = document.createElement("a");
    bulle.href = lettre.url;
    bulle.className = "courrier-bulle";
    bulle.setAttribute("data-log-id", "courrier-bulle");
    bulle.setAttribute("aria-label", lettre.voix.text);
    var rond = document.createElement("span");
    rond.className = "courrier-bulle-visage";
    var initiale = (lettre.de || "?").charAt(0).toUpperCase();
    if (lettre.visage) {
      var img = document.createElement("img");
      img.alt = "";
      img.src = lettre.visage;
      img.onerror = function () { img.remove(); rond.textContent = initiale; };
      rond.appendChild(img);
    } else {
      rond.textContent = initiale;
    }
    bulle.appendChild(rond);
    bulle.insertAdjacentHTML("beforeend",
      '<svg class="courrier-enveloppe" viewBox="0 0 100 72" aria-hidden="true">' +
      '<rect x="3" y="3" width="94" height="66" rx="10"/><path d="M8 10l42 34 42-34"/></svg>');
    document.body.appendChild(bulle);
    annoncer(lettre);
  }

  function regarder() {
    if (document.hidden) return;
    fetch("/api/courrier", { cache: "no-store" })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        if (!data) return;
        if (data.lettre) {
          if (data.lettre.id !== montree) montrer(data.lettre);
        } else if (bulle) {
          bulle.remove();
          bulle = montree = null;
        }
      })
      .catch(function () {});
  }

  // Retour en arrière : Chrome remontre la page telle quelle, avec la bulle d'un message déjà lu.
  window.addEventListener("pageshow", function (ev) {
    if (!ev.persisted) return;
    if (bulle) bulle.remove();
    bulle = montree = null;
    regarder();
  });

  regarder();
  setInterval(regarder, REGARDER_MS);
})();
