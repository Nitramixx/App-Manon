/* Ma famille : nuage 3D de visages qui flottent comme des bulles.
 * - La souris ou le doigt font des vagues qui écartent les visages.
 * - Toucher un visage : il grossit et dit son prénom (« C'est Mamie ! »).
 *   Son dernier message vocal suit, s'il y en a un ; toucher à côté l'arrête.
 * - De temps en temps un visage grossit et dit « Coucou Manon ! »
 *   (avec sa propre voix si elle a été enregistrée, sinon en silence).
 * Un seul canvas, pas de bibliothèque. Un seul son à la fois via ManonVoix.
 */
(function () {
  var stage = document.getElementById("famille-bassin");
  var cv = document.getElementById("famille-canvas");
  if (!stage || !cv) return;
  var ctx = cv.getContext("2d");
  var proches = [];
  try { proches = JSON.parse(document.getElementById("famille-data").textContent) || []; } catch (e) {}
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var PASTELS = ["#fbc4cb", "#bae6fd", "#bbf7d0", "#fde68a"];
  var BULLES = ["251,196,203", "186,230,253", "187,247,208", "253,230,138"];
  var voix = function () { return window.ManonVoix || null; };

  function sph(r) {
    var u = Math.random() * 2 - 1, t = Math.random() * 6.283, s = Math.sqrt(1 - u * u);
    return [r * s * Math.cos(t), r * u * 0.8, r * s * Math.sin(t)];
  }

  /* Deux tailles par visage : la petite pour flotter, la grande quand la bulle gonfle
   * (jusqu'à 600 px sur un écran Full HD). Agrandir la petite donnerait une photo floue. */
  var PETIT = 256, GRAND = 768;

  /* Visage rond : la photo recadrée au centre, ou l'initiale sur un fond pastel. */
  function rond(p, i, img, S) {
    var c = S / 2, o = document.createElement("canvas");
    o.width = o.height = S;
    var g = o.getContext("2d");
    g.imageSmoothingQuality = "high";
    g.save();
    g.beginPath(); g.arc(c, c, c - S / 40, 0, 7); g.clip();
    g.fillStyle = PASTELS[i % 4]; g.fillRect(0, 0, S, S);
    if (img && img.naturalWidth) {
      var w = img.naturalWidth, h = img.naturalHeight, side = Math.min(w, h);
      // Les visages sont plutôt dans le haut des photos.
      var sx = (w - side) / 2, sy = Math.max(0, (h - side) * 0.3);
      g.drawImage(img, sx, sy, side, side, 0, 0, S, S);
    } else {
      g.fillStyle = "#fff";
      g.font = "900 " + S * 0.48 + "px Lato, Arial, sans-serif";
      g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText((p.nom || "?").charAt(0).toUpperCase(), c, c + S * 0.03);
    }
    g.restore();
    g.strokeStyle = "#fff"; g.lineWidth = S / 20;
    g.beginPath(); g.arc(c, c, c - S * 0.03, 0, 7); g.stroke();
    return o;
  }

  var items = [];
  proches.forEach(function (p, i) {
    var r = 0.55 + Math.random() * 0.45, xyz = sph(r);
    var it = { kind: "f", p: p, img: rond(p, i, null, PETIT), grand: rond(p, i, null, GRAND), x: xyz[0], y: xyz[1], z: xyz[2], ox: 0, oy: 0, vx: 0, vy: 0, base: 96 };
    items.push(it);
    if (p.photo) {
      var im = new Image();
      im.onload = function () {
        it.img = rond(p, i, im, PETIT);
        it.grand = rond(p, i, im, GRAND);
      };
      im.src = p.photo;
    }
  });
  for (var b = 0; b < 220; b++) {
    var xyz = sph(Math.pow(Math.random(), 0.5) * 1.05);
    items.push({ kind: "b", x: xyz[0], y: xyz[1], z: xyz[2], ox: 0, oy: 0, vx: 0, vy: 0,
      base: 3 + Math.random() * 8, ph: Math.random() * 6.28, col: BULLES[b % 4] });
  }

  var W = 0, H = 0, dpr = 1;
  function size() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = stage.clientWidth; H = stage.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingQuality = "high";   // remis à zéro avec la taille du canvas
  }
  if (window.ResizeObserver) { var obs = new ResizeObserver(size); obs.observe(stage); }
  else window.addEventListener("resize", size);
  size();

  var ang = 0, tilt = 0, rip = [], lastRip = { x: -999, y: -999 }, hover = null, hl = null;
  var ptr = { x: -999, y: -999, px: -999, py: -999, dans: false };
  var prochain = performance.now() + 5000;
  var message = false;   // un message vocal joue : personne ne lui coupe la parole
  var appuis = 0;   // un nouvel appui annule le message qui allait suivre

  function pos(e) { var r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
  cv.addEventListener("pointermove", function (e) {
    var q = pos(e);
    ptr.px = ptr.dans ? ptr.x : q[0]; ptr.py = ptr.dans ? ptr.y : q[1];
    ptr.x = q[0]; ptr.y = q[1]; ptr.dans = true;
    if (Math.hypot(q[0] - lastRip.x, q[1] - lastRip.y) > 46) {
      rip.push({ x: q[0], y: q[1], t: 0 }); lastRip = { x: q[0], y: q[1] };
      if (rip.length > 10) rip.shift();
    }
  });
  cv.addEventListener("pointerleave", function () { ptr.dans = false; ptr.x = ptr.y = -999; });
  cv.addEventListener("pointerdown", function (e) {
    var q = pos(e);
    rip.push({ x: q[0], y: q[1], t: 0, big: 1 });
    var it = pick(q[0], q[1]);
    var v = voix(), appui = ++appuis;
    message = false;
    if (!it) { if (v) v.stop(); return; }
    montrer(it, "C'est " + it.p.nom + " !");
    if (!v) return;
    v.sayPrenom(it.p.nom, "coucou").then(function () {
      if (appui !== appuis || !it.p.message) return;
      message = true;
      v.play(it.p.message).then(function () { if (appui === appuis) message = false; });
    });
  });

  function pick(x, y) {
    var best = null;
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      if (it.kind !== "f" || it.sx === undefined) continue;
      if (Math.hypot(x - it.sx, y - it.sy) < it.sr && (!best || it.zz < best.zz)) best = it;
    }
    return best;
  }

  function montrer(it, txt) {
    hl = { it: it, txt: txt, t: 0 };
    prochain = performance.now() + (reduce ? 16000 : 8000 + Math.random() * 5000);
  }

  function coucou() {
    var devant = items.filter(function (i) { return i.kind === "f" && i.zz < -0.1; });
    if (!devant.length) return;
    var it = devant[(Math.random() * devant.length) | 0];
    montrer(it, "Coucou Manon !");
    var v = voix();
    if (window.ManonSon && ManonSon.silence()) return; // spontané : la musique passe avant
    if (v && v.play && it.p.coucou) v.play({ url: it.p.coucou, text: "Coucou Manon !" });
  }

  function ease(t) {
    var up = Math.min(1, t / 0.6), down = t > 2.8 ? Math.max(0, 1 - (t - 2.8) / 0.8) : 1;
    var u = 1 - Math.pow(1 - up, 3);
    return Math.min(u, down * down * (3 - 2 * down)) + (up < 1 ? Math.sin(up * Math.PI) * 0.12 : 0);
  }

  function pilule(x, y, w, h, r) {
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(x, y, w, h, r); else ctx.rect(x, y, w, h);
  }

  function etiquette(t, x, y) {
    t = t.toUpperCase();
    ctx.font = "900 16px Lato, Arial, sans-serif";
    var w = ctx.measureText(t).width + 24;
    ctx.fillStyle = "#f472b6"; pilule(x - w / 2, y - 14, w, 28, 14); ctx.fill();
    ctx.strokeStyle = "#fff"; ctx.lineWidth = 3; ctx.stroke();
    ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(t, x, y + 1);
  }

  function bulle(t, x, y, a) {
    t = t.toUpperCase();
    ctx.save(); ctx.globalAlpha = a;
    var petit = W < 520;
    ctx.font = "900 " + (petit ? 24 : 32) + "px Lato, Arial, sans-serif";
    var w = ctx.measureText(t).width + 40, h = petit ? 50 : 62;
    var bx = Math.max(10, Math.min(W - w - 10, x - w / 2)), by = Math.max(10, y - h);
    ctx.fillStyle = "#f472b6";
    ctx.shadowColor = "rgba(0,0,0,.14)"; ctx.shadowBlur = 14; ctx.shadowOffsetY = 4;
    pilule(bx, by, w, h, h / 2); ctx.fill();
    ctx.shadowBlur = 0; ctx.shadowOffsetY = 0;
    ctx.strokeStyle = "#fff"; ctx.lineWidth = 4; ctx.stroke();
    var tx = Math.max(bx + 24, Math.min(bx + w - 24, x));
    ctx.beginPath(); ctx.moveTo(tx - 11, by + h - 2); ctx.lineTo(tx + 11, by + h - 2); ctx.lineTo(tx, by + h + 13); ctx.fill();
    ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(t, bx + w / 2, by + h / 2 + 1);
    ctx.restore();
  }

  /* Arrivée depuis une bulle de l'accueil : cette personne dit coucou en premier. */
  var invite = null;
  try { invite = new URLSearchParams(location.search).get("coucou"); } catch (e) {}
  var accueilli = !invite;

  function accueillir() {
    accueilli = true;
    var it = null;
    for (var i = 0; i < items.length; i++) {
      if (items[i].kind === "f" && items[i].p.nom === invite) { it = items[i]; break; }
    }
    if (!it) return;
    montrer(it, "Coucou Manon !");
    var v = voix();
    if (!v) return;
    if (v.play && it.p.coucou) v.play({ url: it.p.coucou, text: "Coucou Manon !" });
    else v.sayPrenom(it.p.nom, "coucou");
  }

  var last = performance.now(), entreeFinie = false;
  var v0 = voix();
  if (v0 && v0.entree) v0.entree.then(function () { entreeFinie = true; }, function () { entreeFinie = true; });
  else entreeFinie = true;

  function frame(now) {
    var dt = Math.min(0.05, (now - last) / 1000); last = now;
    ang += dt * (reduce ? 0.03 : 0.09);
    var tt = ptr.dans ? (ptr.y / H - 0.5) * 0.35 : 0;
    tilt += (tt - tilt) * dt * 2;
    if (entreeFinie && !accueilli) accueillir();
    else if (entreeFinie && now > prochain && !hl && !message) coucou();

    var cx = W / 2, cy = H * 0.5, R = Math.min(W * 0.42, H * 0.6);
    var ca = Math.cos(ang), sa = Math.sin(ang), ct = Math.cos(tilt), st = Math.sin(tilt);
    var mvx = ptr.x - ptr.px, mvy = ptr.y - ptr.py, sp = Math.min(60, Math.hypot(mvx, mvy));
    ptr.px = ptr.x; ptr.py = ptr.y;
    rip.forEach(function (r) { r.t += dt; });
    rip = rip.filter(function (r) { return r.t < (r.big ? 2.2 : 1.6); });

    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      var x = it.x * ca + it.z * sa, z = -it.x * sa + it.z * ca, y = it.y;
      var y2 = y * ct - z * st; z = y * st + z * ct; y = y2;
      if (it.kind === "b") y += Math.sin(now / 1300 + it.ph) * 0.02;
      var f = 2.6 / (2.6 + z);
      it.zz = z;
      var bx = cx + x * R * f, by = cy + y * R * f, fx = 0, fy = 0;
      // L'eau : poussée du geste, puis les ronds qui s'étendent.
      if (ptr.dans) {
        var dx = bx + it.ox - ptr.x, dy = by + it.oy - ptr.y, d = Math.hypot(dx, dy) || 1, rad = 150;
        if (d < rad) {
          var k0 = Math.pow(1 - d / rad, 2) * (8 + sp * 3.2);
          fx += dx / d * k0 + mvx * (1 - d / rad) * 1.6;
          fy += dy / d * k0 + mvy * (1 - d / rad) * 1.6;
        }
      }
      for (var j = 0; j < rip.length; j++) {
        var r = rip[j], life = r.big ? 2.2 : 1.6, rr = r.t * (r.big ? 260 : 200);
        var ex = bx + it.ox - r.x, ey = by + it.oy - r.y, de = Math.hypot(ex, ey) || 1, band = Math.abs(de - rr);
        if (band < 34) {
          var a = (1 - band / 34) * (1 - r.t / life) * (r.big ? 140 : 70);
          fx += ex / de * a; fy += ey / de * a;
        }
      }
      var k = 40, damp = reduce ? 12 : 3.5, m = it.kind === "f" ? 1.6 : 1;
      it.vx += (fx * 10 - k * it.ox - damp * it.vx) / m * dt;
      it.vy += (fy * 10 - k * it.oy - damp * it.vy) / m * dt;
      it.ox += it.vx * dt; it.oy += it.vy * dt;
      it.sx = bx + it.ox; it.sy = by + it.oy;
      var s = it.base * f * (R / 300);
      if (hl && hl.it === it) {
        // Le visage qui parle vient vers le milieu pour ne jamais sortir de l'écran.
        var e0 = ease(hl.t);
        s *= 1 + 1.4 * e0;
        it.sx += (cx - it.sx) * 0.5 * e0;
        it.sy += (cy + H * 0.06 - it.sy) * 0.5 * e0;
      }
      it.sr = it.kind === "f" ? s / 2 : s;
    }

    hover = ptr.dans ? pick(ptr.x, ptr.y) : null;
    cv.style.cursor = hover ? "pointer" : "crosshair";
    ctx.clearRect(0, 0, W, H);

    rip.forEach(function (r) {
      var life = r.big ? 2.2 : 1.6, rr = r.t * (r.big ? 260 : 200), a = 1 - r.t / life;
      ctx.strokeStyle = "rgba(244,114,182," + a * 0.35 + ")"; ctx.lineWidth = 2 * a + 0.5;
      ctx.beginPath(); ctx.ellipse(r.x, r.y, rr, rr * 0.92, 0, 0, 7); ctx.stroke();
      if (rr > 20) {
        ctx.strokeStyle = "rgba(125,211,252," + a * 0.3 + ")";
        ctx.beginPath(); ctx.ellipse(r.x, r.y, rr * 0.7, rr * 0.64, 0, 0, 7); ctx.stroke();
      }
    });

    var order = items.slice().sort(function (p, q) { return q.zz - p.zz; });
    if (hl) { order.splice(order.indexOf(hl.it), 1); order.push(hl.it); }
    for (var n = 0; n < order.length; n++) {
      var o = order[n], depth = Math.max(0.25, Math.min(1, (1.4 - o.zz) / 1.9));
      if (o.kind === "b") {
        ctx.fillStyle = "rgba(" + o.col + "," + (0.3 + 0.55 * depth) + ")";
        ctx.beginPath(); ctx.arc(o.sx, o.sy, o.sr, 0, 7); ctx.fill();
        ctx.strokeStyle = "rgba(255,255,255," + 0.9 * depth + ")"; ctx.lineWidth = 1.5; ctx.stroke();
        ctx.fillStyle = "rgba(255,255,255," + 0.8 * depth + ")";
        ctx.beginPath(); ctx.arc(o.sx - o.sr * 0.35, o.sy - o.sr * 0.35, o.sr * 0.28, 0, 7); ctx.fill();
        continue;
      }
      var vedette = (hl && hl.it === o) || o === hover;
      ctx.globalAlpha = hl && hl.it === o ? 1 : 0.45 + 0.55 * depth;
      if (vedette) { ctx.shadowColor = "rgba(244,114,182,.65)"; ctx.shadowBlur = 26; }
      else { ctx.shadowColor = "rgba(0,0,0,.15)"; ctx.shadowBlur = 12; ctx.shadowOffsetY = 4; }
      ctx.drawImage(o.sr * 2 * dpr > PETIT ? o.grand : o.img, o.sx - o.sr, o.sy - o.sr, o.sr * 2, o.sr * 2);
      ctx.shadowBlur = 0; ctx.shadowOffsetY = 0; ctx.globalAlpha = 1;
      if (o === hover && !(hl && hl.it === o)) etiquette(o.p.nom, o.sx, o.sy + o.sr + 18);
    }
    if (hl) {
      hl.t += dt;
      var e = ease(hl.t);
      if (e > 0.3) bulle(hl.txt, hl.it.sx, hl.it.sy - hl.it.sr - 14, Math.min(1, (e - 0.3) / 0.4));
      if (hl.t > 3.6) hl = null;
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
