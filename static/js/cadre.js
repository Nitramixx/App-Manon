/* La musique qui continue pendant que Manon se promène dans l'appli.
 *
 * Cette page ne se recharge jamais : l'appli s'affiche dans l'iframe. La page
 * Musique passe le relais en partant (prendre), et le reprend en revenant (ceder).
 * Les autres pages parlent au lecteur à travers static/js/son.js.
 */
(function () {
  var BAISSE = 0.15;         // volume de la musique pendant une phrase
  var ECHECS_MAX = 5;        // fichiers illisibles de suite avant d'abandonner

  var appli = document.getElementById("appli");
  var audio = document.getElementById("musique");
  var bouton = document.getElementById("musique-bouton");

  var piste = null;          // { titre, src, tag, index }
  var volume = 1;
  var enPause = false;       // pause choisie avec le bouton
  var suspendue = false;     // pause imposée par la page (vidéo, histoire, école…)
  var phrases = 0;           // voix en cours
  var echecs = 0;
  var fondu = null;

  function joue() {
    return !!piste && !enPause && !suspendue;
  }

  function regler() {
    clearInterval(fondu);
    fondu = setInterval(function () {
      var cible = volume * (phrases > 0 ? BAISSE : 1);
      var ecart = cible - audio.volume;
      if (Math.abs(ecart) < 0.05) { audio.volume = cible; clearInterval(fondu); return; }
      audio.volume += ecart * 0.35;
    }, 30);
  }

  function appliquer() {
    if (joue()) {
      if (audio.paused) {
        audio.play().catch(function (err) {
          // Chrome refuse sans geste de Manon : le bouton reste là pour relancer.
          if (err && err.name === "NotAllowedError") { enPause = true; appliquer(); }
        });
      }
    } else if (!audio.paused) {
      audio.pause();
    }
    bouton.hidden = !piste || suspendue;
    bouton.classList.toggle("en-pause", enPause);
    bouton.setAttribute("aria-label", enPause ? "Remettre la musique" : "Mettre la musique en pause");
  }

  function charger(src, temps) {
    var url = new URL(src, location.href).href;
    if (audio.src !== url) audio.src = url;
    // Avant les métadonnées, Chrome retient cette position et démarre dessus.
    audio.currentTime = temps || 0;
  }

  function oublier() {
    piste = null;
    enPause = false;
    appliquer();
  }

  function suivante() {
    var avant = piste;
    if (!avant) return;
    var url = "/api/musique/suivante?titre=" + encodeURIComponent(avant.titre);
    if (avant.tag) url += "&tag=" + encodeURIComponent(avant.tag) + "&index=" + avant.index;
    fetch(url, { cache: "no-store" })
      .then(function (res) { return res.ok ? res.json() : null; })
      .catch(function () { return null; })
      .then(function (prochaine) {
        if (piste !== avant) return; // entre-temps, la page Musique a repris la main
        if (!prochaine) { oublier(); return; }
        piste = prochaine;
        charger(piste.src, 0);
        appliquer();
      });
  }

  audio.addEventListener("playing", function () { echecs = 0; });
  audio.addEventListener("ended", suivante);
  audio.addEventListener("error", function () {
    if (!piste) return;
    echecs++;
    if (echecs >= ECHECS_MAX) { echecs = 0; oublier(); } else suivante();
  });

  // Le clavier (écriture, histoires) doit rester dans l'appli.
  function rendreClavier() {
    if (document.activeElement !== appli) appli.focus();
  }
  bouton.addEventListener("pointerdown", function (ev) { ev.preventDefault(); });
  bouton.addEventListener("click", function () {
    enPause = !enPause;
    appliquer();
    rendreClavier();
    try {
      appli.contentWindow.ManonLog.event(enPause ? "musique_pause" : "musique_reprise", { titre: piste.titre });
    } catch (e) {}
  });
  appli.addEventListener("load", function () {
    rendreClavier();
    try { document.title = appli.contentDocument.title || document.title; } catch (e) {}
  });

  window.ManonMusique = {
    joue: joue,

    /* --- Pages et jeux, par son.js --- */
    pageArrive: function (mode) {
      suspendue = mode === "pause";
      phrases = 0;
      regler();
      appliquer();
    },
    pagePart: function () { phrases = 0; regler(); },
    suspendre: function () { suspendue = true; appliquer(); },
    baisser: function () { phrases++; regler(); },
    remonter: function () { phrases = Math.max(0, phrases - 1); regler(); },
    /* Adresse de la page Musique sur le titre en cours, ou null. */
    page: function () {
      if (!piste) return null;
      if (piste.tag) return "/music/playlist/" + encodeURIComponent(piste.tag) + "?index=" + piste.index;
      return "/music?titre=" + encodeURIComponent(piste.titre);
    },

    /* --- Page Musique --- */
    etat: function () {
      return piste && { titre: piste.titre, temps: audio.currentTime, volume: volume };
    },
    /* Ouvre le fichier d'avance, pour que le relais soit immédiat. */
    preparer: function (src) { if (!piste) charger(src, 0); },
    prendre: function (nouvelle, temps, niveau) {
      piste = nouvelle;
      enPause = false;
      volume = niveau;
      audio.volume = niveau;
      charger(piste.src, temps);
      appliquer();
    },
    ceder: oublier
  };

  // L'appli ne se charge qu'une fois le lecteur prêt : ses pages le cherchent aussitôt.
  appli.src = appli.getAttribute("data-src");
})();
