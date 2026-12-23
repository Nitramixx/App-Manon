/* La photo d'un proche, ouverte en grand.
 * - Affichée : elle compte comme « vue », et la personne le voit sur son téléphone.
 * - Le cœur part au premier appui. Les appuis suivants refont l'animation : jamais
 *   d'erreur, rien à annuler.
 */
(function () {
  var page = document.getElementById("courrier");
  var photo = document.getElementById("courrier-photo");
  var coeur = document.getElementById("courrier-coeur");
  if (!page || !photo || !coeur) return;
  var base = "/api/courrier/" + page.getAttribute("data-id") + "/";
  var voix = JSON.parse(page.getAttribute("data-voix"));
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function noter(quoi) {
    fetch(base + quoi, { method: "POST", keepalive: true }).catch(function () {});
  }

  if (photo.complete && photo.naturalWidth) noter("vu");
  else photo.addEventListener("load", function () { noter("vu"); });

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
    if (window.ManonVoix) window.ManonVoix.play(voix);
  });
})();
