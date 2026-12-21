/* Accueil : de temps en temps, une bulle avec le visage d'un proche remonte
 * du bas de l'écran. Si Manon l'attrape, le bassin « Ma famille » s'ouvre
 * et cette personne lui dit coucou.
 * Une ou deux bulles à la fois, lentes, jamais par-dessus le bandeau.
 */
(function () {
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce) return;
  var PASTELS = ["#fbc4cb", "#bae6fd", "#bbf7d0", "#fde68a"];
  var MAX = 2;
  var proches = [];
  var bulles = [];
  var dernier = -1;

  function bulle() {
    if (!proches.length || bulles.length >= MAX || document.hidden) return;
    var i = (Math.random() * proches.length) | 0;
    if (proches.length > 1 && i === dernier) i = (i + 1) % proches.length;
    dernier = i;
    var p = proches[i];
    var el = document.createElement("button");
    el.type = "button";
    el.className = "famille-bulle";
    el.setAttribute("aria-label", p.nom);
    el.setAttribute("data-log-id", "accueil-bulle-famille");
    el.style.background = PASTELS[i % 4];
    if (p.photo) {
      var img = document.createElement("img");
      img.alt = "";
      img.src = p.photo;
      img.onerror = function () { img.remove(); el.textContent = p.nom.charAt(0).toUpperCase(); };
      el.appendChild(img);
    } else {
      el.textContent = (p.nom || "?").charAt(0).toUpperCase();
    }
    document.body.appendChild(el);

    var taille = 96 + Math.random() * 24;
    var W = window.innerWidth, H = window.innerHeight;
    var b = {
      el: el, p: p, x: 40 + Math.random() * (W - 80 - taille), y: H + 10,
      vitesse: 38 + Math.random() * 14, phase: Math.random() * 6.28, taille: taille, prise: false
    };
    el.style.width = el.style.height = taille + "px";
    var haut = (document.querySelector("header") || { getBoundingClientRect: function () { return { bottom: 0 }; } })
      .getBoundingClientRect().bottom;
    b.fin = haut + 10;
    el.addEventListener("pointerdown", function (ev) {
      ev.preventDefault();
      if (b.prise) return;
      b.prise = true;
      el.classList.add("prise");
      if (window.ManonVoix) window.ManonVoix.stop();
      setTimeout(function () {
        window.location.href = "/famille?coucou=" + encodeURIComponent(p.nom);
      }, 450);
    });
    bulles.push(b);
  }

  var last = performance.now();
  function frame(now) {
    var dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    for (var i = bulles.length - 1; i >= 0; i--) {
      var b = bulles[i];
      if (!b.prise) {
        b.y -= b.vitesse * dt;
        b.phase += dt * 0.9;
      }
      var x = b.x + Math.sin(b.phase) * 24;
      var fondu = Math.min(1, Math.max(0, (b.y - b.fin) / 120));
      b.el.style.transform = "translate(" + x + "px," + b.y + "px)";
      b.el.style.opacity = b.prise ? 1 : fondu;
      if (!b.prise && b.y < b.fin) {
        b.el.remove();
        bulles.splice(i, 1);
      }
    }
    requestAnimationFrame(frame);
  }

  fetch("/api/famille", { cache: "no-store" })
    .then(function (res) { return res.ok ? res.json() : []; })
    .then(function (data) {
      proches = Array.isArray(data) ? data : [];
      if (!proches.length) return;
      setTimeout(bulle, 4000);
      setInterval(function () { if (Math.random() < 0.7) bulle(); }, 9000);
      requestAnimationFrame(frame);
    })
    .catch(function () {});
})();
