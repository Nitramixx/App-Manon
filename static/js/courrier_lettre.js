/* Ce qu'un proche a envoyé, ouvert en grand : photo, vidéo ou message vocal.
 * - Photo affichée, vidéo ou vocal lancé : « vu », et la personne le voit sur son téléphone.
 * - Vidéo et vocal partent seuls. Un appui les met en pause, un autre les relance.
 * - Le cœur part au premier appui. Les appuis suivants refont l'animation : jamais
 *   d'erreur, rien à annuler.
 */
(function () {
  var page = document.getElementById("courrier");
  var photo = document.getElementById("courrier-photo");
  var media = document.getElementById("courrier-media");
  var jouer = document.getElementById("courrier-jouer");
  var coeur = document.getElementById("courrier-coeur");
  if (!page || !coeur) return;
  var base = "/api/courrier/" + page.getAttribute("data-id") + "/";
  var voix = JSON.parse(page.getAttribute("data-voix"));
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function noter(quoi) {
    fetch(base + quoi, { method: "POST", keepalive: true }).catch(function () {});
  }

  if (photo) {
    if (photo.complete && photo.naturalWidth) noter("vu");
    else photo.addEventListener("load", function () { noter("vu"); });
  }

  if (media) {
    var lancer = function () {
      if (window.ManonVoix) window.ManonVoix.stop();
      media.play().catch(function () {});   // refusé : le triangle reste, Manon le touche
    };
    media.addEventListener("playing", function () { noter("vu"); }, { once: true });
    media.addEventListener("playing", function () { jouer.classList.add("joue"); });
    ["pause", "ended"].forEach(function (nom) {
      media.addEventListener(nom, function () { jouer.classList.remove("joue"); });
    });
    jouer.addEventListener("click", function () {
      if (media.paused) lancer(); else media.pause();
    });
    lancer();
  }

  function envolee() {
    if (reduce) return;
    var r = coeur.getBoundingClientRect();
    for (var i = 0; i < 9; i++) {
      var c = coeur.querySelector("svg").cloneNode(true);
      c.setAttribute("class", "courrier-envol");
      c.style.left = r.left + r.width / 2 + "px";
      c.style.top = r.top + "px";
      c.style.setProperty("--dx", (Math.random() * 2 - 1) * 220 + "px");
      c.style.setProperty("--dy", -(260 + Math.random() * 320) + "px");
      c.style.animationDelay = i * 60 + "ms";
      c.addEventListener("animationend", function () { this.remove(); });
      document.body.appendChild(c);
    }
  }

  coeur.addEventListener("click", function () {
    if (!coeur.classList.contains("donne")) noter("coeur");
    coeur.classList.add("donne");
    envolee();
    // Pendant une vidéo ou un vocal, le cœur s'envole sans couvrir la voix du proche.
    if (window.ManonVoix && (!media || media.paused)) window.ManonVoix.play(voix);
  });
})();
