/* Compter : quelqu'un a faim, Manon lui donne à manger.
 *
 * Cinq petits essais par séance (services/compter.py) :
 *   regarde  la voix compte et dit le total ;
 *   repete   elle touche, la voix dit « Un ! », elle redit (micro facultatif) ;
 *   donne    elle choisit seule combien, puis touche le personnage : c'est fini ;
 *   montre   elle désigne la bonne assiette entre deux.
 *
 * - Toucher répond toujours, et rien ne valide ni ne décide à sa place.
 * - Une erreur se recompte ensemble et se corrige. Jamais d'écran « faux ».
 * - Ne pas répéter ne bloque pas : on redit une fois, puis on continue.
 */
(function () {
  function el(id) { return document.getElementById(id); }
  var pick = el("compter-pick");
  var play = el("compter-play");
  var party = el("compter-party");
  var scene = el("compter-scene");
  var perso = el("compter-perso");
  var zone = el("compter-assiette");
  var reserve = el("compter-reserve");
  var main = el("compter-main");
  var avance = el("compter-avance");
  var bouche = el("compter-bouche");
  var partyPerso = el("compter-party-perso");
  var again = el("compter-again");
  if (!pick || !play || !scene || !reserve) return;

  var APPARITION_MAX = 1500;  // la nourriture arrive au plus tard après ce délai
  var REBOND = 280;           // deux touchers plus rapprochés comptent pour un seul
  var RELANCE = 6000;
  var MAIN = 500;             // la main montre quoi toucher, à chaque fois
  var FINI = 3500;            // sans nouveau geste : « C'est fini ? Touche-moi ! »
  var VOL = 420;
  var ECOUTE = 6000;          // temps laissé pour répéter
  var ECOUTE_BIS = 4500;      // après avoir redit le nombre
  var SANS_MICRO = 2000;      // pause pour répéter quand il n'y a pas de micro

  var theme = "princesse";
  var prenom = "";            // thème « famille » : qui a faim
  var session = null;
  var index = 0;
  var trial = null;
  var ferme = true;           // vrai quand l'app parle ou bouge : ses gestes attendent
  var debut = 0;
  var dernierToucher = 0;
  var minuteur = null;
  var jetonMain = 0;
  var donnes = [];            // [{creux, aliment}] dans l'ordre
  var essais = 0;             // combien de fois elle a dit « c'est fini »
  var aide = false;
  var ecouteEnCours = null;
  var envoi = Promise.resolve();

  function attendre(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  /* Dit une phrase et lui laisse une durée minimale, même si un son manque. */
  function phrase(line, minimum) {
    return Promise.all([dire(line), attendre(minimum || 0)]);
  }

  /* --- La voix : une phrase coupe la précédente, jamais de file d'attente. --- */
  var clips = {};
  var voixJeton = 0;
  var audioEnCours = null;
  var finEnCours = null;

  function taire() {
    voixJeton += 1;
    if (audioEnCours) { try { audioEnCours.pause(); } catch (e) {} }
    audioEnCours = null;
    try { window.speechSynthesis.cancel(); } catch (e) {}
    if (finEnCours) finEnCours();
  }

  function preparer(line) {
    if (!line || !line.url || clips[line.url]) return;
    var audio = new Audio(line.url);
    audio.preload = "auto";
    clips[line.url] = audio;
  }

  function voixFrancaise() {
    var meilleure = null;
    var score = -1;
    try {
      (window.speechSynthesis.getVoices() || []).forEach(function (voix) {
        var nom = (voix.name || "").toLowerCase();
        if ((voix.lang || "").toLowerCase().indexOf("fr") !== 0) return;
        var points = /natural|neural|online/.test(nom) ? 20 : (/google/.test(nom) ? 12 : 1);
        if (points > score) { score = points; meilleure = voix; }
      });
    } catch (e) {}
    return meilleure;
  }

  function dire(line) {
    taire();
    var jeton = voixJeton;
    return new Promise(function (resolve) {
      var fini = false;
      var securite = setTimeout(finir, 6000);
      function finir() {
        if (fini) return;
        fini = true;
        clearTimeout(securite);
        if (finEnCours === finir) finEnCours = null;
        resolve();
      }
      finEnCours = finir;
      if (!line || !line.text) { finir(); return; }
      function parler() {
        if (jeton !== voixJeton || !window.speechSynthesis) { finir(); return; }
        try {
          var phrase = new SpeechSynthesisUtterance(line.text);
          phrase.lang = "fr-FR";
          phrase.rate = 0.9;
          var voix = voixFrancaise();
          if (voix) phrase.voice = voix;
          phrase.onend = finir;
          phrase.onerror = finir;
          window.speechSynthesis.speak(phrase);
        } catch (e) { finir(); }
      }
      if (!line.url) { parler(); return; }
      preparer(line);
      var audio = clips[line.url];
      audioEnCours = audio;
      audio.onended = finir;
      audio.onerror = parler;
      try { audio.currentTime = 0; } catch (e) {}
      var lecture = audio.play();
      if (lecture && lecture.catch) lecture.catch(function () { if (jeton === voixJeton) parler(); });
    });
  }

  function pop(hauteur) {
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      var ctx = window.__a || (window.__a = new Ctx());
      var o = ctx.createOscillator();
      var g = ctx.createGain();
      o.type = "sine";
      o.frequency.value = hauteur;
      g.gain.value = 0.07;
      o.connect(g);
      g.connect(ctx.destination);
      o.start();
      g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.16);
      o.stop(ctx.currentTime + 0.18);
    } catch (e) {}
  }

  /* --- Dessin --- */
  function image(classe) {
    var img = document.createElement("img");
    img.src = session.aliment;
    img.alt = "";
    img.draggable = false;
    if (classe) img.className = classe;
    return img;
  }

  function rejouer(element, classe) {
    element.classList.remove(classe);
    void element.offsetWidth;
    element.classList.add(classe);
  }

  function creuxVide(trace) {
    var creux = document.createElement("div");
    creux.className = "compter-creux" + (trace ? "" : " sans-trace");
    zone.appendChild(creux);
    return creux;
  }

  function prochainCreux() {
    return zone.querySelector(".compter-creux:not(.plein)") || creuxVide(false);
  }

  function voler(depuis, vers) {
    var a = depuis.getBoundingClientRect();
    var b = vers.getBoundingClientRect();
    var volant = image("compter-volant");
    volant.style.left = a.left + a.width / 2 + "px";
    volant.style.top = a.top + a.height / 2 + "px";
    document.body.appendChild(volant);
    volant.getBoundingClientRect();
    volant.style.transition = "transform " + VOL + "ms cubic-bezier(.3,.7,.4,1)";
    volant.style.transform = "translate(-50%,-50%) translate("
      + ((b.left + b.width / 2) - (a.left + a.width / 2)) + "px,"
      + ((b.top + b.height / 2) - (a.top + a.height / 2)) + "px)";
    return attendre(VOL).then(function () { volant.remove(); });
  }

  function poser(depuis, creux) {
    creux.classList.add("plein");
    return voler(depuis, creux).then(function () {
      if (!creux.classList.contains("plein")) return;
      creux.replaceChildren(image());
      rejouer(creux, "pose");
    });
  }

  function cacherMain() {
    jetonMain += 1;
    main.hidden = true;
    main.className = "compter-main";
  }

  /* La main montre un geste : « donne » (vers l'assiette) ou « touche » (sur place). */
  function montrerMain(cible, geste) {
    if (!cible) return;
    var a = cible.getBoundingClientRect();
    main.style.left = a.left + a.width / 2 + "px";
    main.style.top = a.top + a.height * 0.6 + "px";
    main.hidden = false;
    rejouer(main, geste);
  }

  /* Peu après, si elle n'a encore rien touché : la main montre. */
  function bientotMontrer(action) {
    var jeton = jetonMain;
    attendre(MAIN).then(function () { if (jeton === jetonMain && !ferme) action(); });
  }

  function relancer(action, delai) {
    clearTimeout(minuteur);
    minuteur = setTimeout(function () {
      if (ferme) return;
      action();
      relancer(action, RELANCE + 3000);
    }, delai || RELANCE);
  }

  function calmer() {
    clearTimeout(minuteur);
    cacherMain();
  }

  function tropVite() {
    var maintenant = Date.now();
    if (maintenant - dernierToucher < REBOND) return true;
    dernierToucher = maintenant;
    return false;
  }

  function remplirReserve(combien, toucher) {
    for (var i = 0; i < combien; i++) {
      var bouton = document.createElement("button");
      bouton.type = "button";
      bouton.className = "compter-aliment";
      bouton.setAttribute("data-log-id", "compter-donner");
      bouton.setAttribute("aria-label", "Donner");
      bouton.appendChild(image());
      bouton.addEventListener("click", function (event) {
        if (tropVite()) return;
        toucher(event.currentTarget);
      });
      reserve.appendChild(bouton);
    }
  }

  function prochainAliment() {
    return reserve.querySelector(".compter-aliment:not(.parti)");
  }

  function montrerDonner() {
    var cible = prochainAliment();
    if (!cible) return;
    rejouer(cible, "appelle");
    montrerMain(cible, "donne");
  }

  /* La voix d'abord, puis la nourriture : jamais d'objet visible qui ne répond pas. */
  function ouvrirReserve() {
    return Promise.race([dire(trial.lines.intro), attendre(APPARITION_MAX)]).then(function () {
      reserve.classList.remove("attend");
      ferme = false;
    });
  }

  /* --- Fin d'un essai --- */
  function noter(resultat) {
    var corps = {
      n: trial.n, kind: trial.kind, premier: resultat.premier !== false, aide: aide,
      repetes: resultat.repetes || 0, attendus: resultat.attendus || 0,
      duree: (Date.now() - debut) / 1000
    };
    envoi = envoi.then(function () {
      return fetch("/compter/api/resultat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corps),
        keepalive: true
      });
    }).catch(function () {});
  }

  function manger() {
    zone.classList.add("mange");
    rejouer(perso, "saute");
    return attendre(700);
  }

  function reussir(resultat, total) {
    ferme = true;
    calmer();
    noter(resultat);
    reserve.classList.add("range");
    scene.classList.add("est-content");
    avance.style.width = ((index + 1) / session.trials.length) * 100 + "%";
    return phrase(trial.lines.bravo, 1000).then(function () {
      zone.classList.add("ensemble");
      return phrase(total, 1200);
    }).then(manger);
  }

  /* --- 1. Regarde : la voix compte en donnant, puis dit le total. --- */
  function regarde() {
    var signe = document.createElement("div");
    signe.className = "compter-signe";
    signe.textContent = "👀";
    reserve.appendChild(signe);
    reserve.classList.remove("attend");
    for (var t = 0; t < trial.n; t++) creuxVide(true);
    var suite = phrase(trial.lines.intro, 1100);
    zone.querySelectorAll(".compter-creux").forEach(function (creux, rang) {
      suite = suite.then(function () {
        pop(520);
        poser(signe, creux);
        return phrase(trial.lines.counts[rang], 1150);
      });
    });
    return suite.then(function () { return attendre(250); }).then(function () {
      zone.classList.add("ensemble");
      scene.classList.add("est-content");
      noter({});
      avance.style.width = ((index + 1) / session.trials.length) * 100 + "%";
      return phrase(trial.lines.cest, 1600);
    }).then(manger);
  }

  /* --- 2. Répète après moi --- */
  function montrerBouche(etat) {
    bouche.hidden = !etat;
    bouche.className = "compter-bouche" + (etat ? " " + etat : "");
    bouche.firstElementChild.textContent = etat === "entendu" ? "⭐" : "👄";
    reserve.classList.toggle("ecoute", !!etat);
  }

  function niveauBouche(volume, seuil) {
    bouche.style.setProperty("--voix", Math.min(1, volume / (seuil * 2)).toFixed(2));
  }

  function repete() {
    var repetes = 0;
    var muets = 0;
    var termine;
    var fini = new Promise(function (resolve) { termine = resolve; });
    for (var t = 0; t < trial.n; t++) creuxVide(true);

    function tendreLOreille(duree) {
      montrerBouche("ecoute");
      return new Promise(function (resolve) {
        var arret = null;
        var touches = 0;
        var ouverture = Date.now();
        // Toucher la nourriture pendant l'écoute : la bouche répond, « à toi de parler ».
        // Si elle insiste (3 fois après le début), on avance : jamais bloquée.
        ecouteEnCours = function () {
          rejouer(bouche, "rappel");
          if (!window.ManonEcoute.ouvert()) { resolve(false); return; }
          if (Date.now() - ouverture > 1500) touches += 1;
          if (touches >= 3 && arret) arret();
        };
        if (!window.ManonEcoute.ouvert()) { attendre(duree).then(function () { resolve(false); }); return; }
        window.ManonEcoute.attendreVoix(duree, {
          sensibilite: session.micro.sensibilite,
          niveau: niveauBouche,
          arret: function (couper) { arret = couper; }
        }).then(resolve);
      }).then(function (entendu) { ecouteEnCours = null; return entendu; });
    }

    function ecouter(line) {
      if (!window.ManonEcoute.ouvert()) return tendreLOreille(SANS_MICRO).then(function () { montrerBouche(null); });
      // 200 ms : l'écho de la voix de l'app ne doit pas compter comme la sienne.
      return attendre(200).then(function () {
        return tendreLOreille(muets >= 2 ? 2500 : ECOUTE);
      }).then(function (entendu) {
        if (entendu || muets >= 2) return entendu;
        return dire(line).then(function () { return attendre(200); })
          .then(function () { return tendreLOreille(ECOUTE_BIS); });
      }).then(function (entendu) {
        if (!entendu) { muets += 1; montrerBouche(null); return null; }
        muets = 0;
        repetes += 1;
        montrerBouche("entendu");
        pop(780);
        rejouer(perso, "saute");
        return attendre(650).then(function () { montrerBouche(null); });
      });
    }

    function toucher(aliment) {
      if (ecouteEnCours) { ecouteEnCours(); return; }
      if (ferme || aliment.classList.contains("parti")) return;
      ferme = true;
      calmer();
      aliment.classList.add("parti");
      var creux = prochainCreux();
      var line = trial.lines.counts[donnes.length];
      donnes.push({ creux: creux, aliment: aliment });
      pop(520);
      poser(aliment, creux);
      phrase(line, VOL + 100).then(function () { return ecouter(line); }).then(function () {
        if (donnes.length >= trial.n) {
          var micro = window.ManonEcoute.ouvert();
          window.ManonEcoute.fermer();
          termine({ repetes: repetes, attendus: micro ? trial.n : 0 });
          return;
        }
        ferme = false;
        bientotMontrer(montrerDonner);
        relancer(montrerDonner);
      });
    }

    remplirReserve(trial.n, toucher);
    (session.micro.actif ? window.ManonEcoute.ouvrir() : Promise.resolve(false))
      .then(ouvrirReserve).then(function () {
        relancer(function () { dire(trial.lines.intro); montrerDonner(); });
        bientotMontrer(montrerDonner);
      });
    return fini.then(function (resultat) { return reussir(resultat, trial.lines.bien); });
  }

  /* --- 3. Donne-moi : elle décide seule, puis touche le personnage. --- */
  function donne() {
    var termine;
    var fini = new Promise(function (resolve) { termine = resolve; });

    function pret() { perso.classList.toggle("pret", donnes.length > 0); }

    function rappel() {
      if (!donnes.length) { dire(trial.lines.intro); montrerDonner(); return; }
      dire(trial.lines.fini);
      montrerMain(perso, "touche");
    }

    function ajouter(aliment) {
      if (ferme || aliment.classList.contains("parti")) return;
      calmer();
      aliment.classList.add("parti");
      var creux = prochainCreux();
      var don = { creux: creux, aliment: aliment };
      donnes.push(don);
      pop(520);
      poser(aliment, creux);
      creux.onclick = function (event) {
        event.stopPropagation();
        if (!tropVite()) retirer(don);
      };
      // D'abord elle compte seule, en silence ; après une erreur, la voix compte avec elle.
      if (essais > 0) dire(trial.lines.counts[donnes.length - 1]);
      pret();
      relancer(rappel, FINI);
    }

    function retirer(don) {
      var rang = donnes.indexOf(don);
      if (ferme || rang < 0) return;
      calmer();
      donnes.splice(rang, 1);
      don.creux.onclick = null;
      don.creux.classList.remove("plein", "surplus", "pose");
      pop(300);
      voler(don.creux, don.aliment).then(function () { don.aliment.classList.remove("parti"); });
      if (don.creux.classList.contains("sans-trace")) don.creux.remove();
      else don.creux.replaceChildren();
      pret();
      relancer(rappel);
    }

    /* « On recompte ! Un, deux. Il y en a deux. Moi, j'en veux trois ! » */
    function recompter() {
      var suite = attendre(200);
      // Sans fichier, on compte tout de suite : pas de voix du navigateur au milieu.
      if (trial.lines.recompte.url) suite = suite.then(function () { return phrase(trial.lines.recompte, 900); });
      donnes.forEach(function (don, rang) {
        suite = suite.then(function () {
          rejouer(don.creux, "compte");
          return phrase(trial.lines.counts[rang], 750);
        });
      });
      return suite.then(function () { return phrase(trial.lines.ya[donnes.length - 1], 900); })
        .then(function () { return attendre(250); })
        .then(function () { return phrase(trial.lines.veut, 900); });
    }

    /* Deuxième erreur : on montre les places manquantes, ou ce qui est en trop. */
    function montrerEcart() {
      aide = true;
      for (var i = donnes.length; i < trial.n; i++) creuxVide(true);
      donnes.slice(trial.n).forEach(function (don) { don.creux.classList.add("surplus"); });
      if (donnes.length > trial.n) montrerMain(donnes[donnes.length - 1].creux, "touche");
      else montrerDonner();
    }

    /* Troisième : le personnage finit avec elle, en comptant. */
    function finirEnsemble() {
      var suite = Promise.resolve();
      while (donnes.length > trial.n) {
        var don = donnes.pop();
        don.creux.remove();
        don.aliment.classList.remove("parti");
      }
      for (var i = donnes.length; i < trial.n; i++) {
        suite = suite.then(function () {
          var aliment = prochainAliment();
          aliment.classList.add("parti");
          var creux = prochainCreux();
          donnes.push({ creux: creux, aliment: aliment });
          poser(aliment, creux);
          return phrase(trial.lines.counts[donnes.length - 1], 900);
        });
      }
      return suite;
    }

    perso.onclick = function (event) {
      event.stopPropagation();
      if (ferme || tropVite()) return;
      rejouer(perso, "saute");
      if (!donnes.length) { dire(trial.lines.intro); montrerDonner(); relancer(rappel); return; }
      ferme = true;
      calmer();
      perso.classList.remove("pret");
      var juste = donnes.length === trial.n;
      if (juste) { termine({ premier: essais === 0 }); return; }
      essais += 1;
      recompter().then(function () {
        if (essais >= 3) return finirEnsemble().then(function () { termine({ premier: false }); });
        ferme = false;
        pret();
        if (essais === 2) montrerEcart();
        relancer(rappel);
        return null;
      });
    };

    remplirReserve(trial.pool, ajouter);
    // La main montre le geste au début seulement : ensuite, elle lui dirait « encore un ».
    ouvrirReserve().then(function () { relancer(rappel); bientotMontrer(montrerDonner); });
    return fini.then(function (resultat) { return reussir(resultat, trial.lines.bien); });
  }

  /* --- 4. Montre-moi : deux assiettes, laquelle en a N ? --- */
  function montre() {
    var termine;
    var fini = new Promise(function (resolve) { termine = resolve; });
    var juste = true;
    zone.classList.add("deux");
    trial.assiettes.forEach(function (combien) {
      var assiette = document.createElement("button");
      assiette.type = "button";
      assiette.className = "compter-choix";
      assiette.setAttribute("data-log-id", "compter-montre-" + (combien === trial.n ? "oui" : "autre"));
      assiette.setAttribute("aria-label", "Assiette");
      for (var i = 0; i < combien; i++) assiette.appendChild(image());
      assiette.addEventListener("click", function (event) {
        event.stopPropagation();
        if (ferme || assiette.classList.contains("ecartee") || tropVite()) return;
        calmer();
        ferme = true;
        if (combien === trial.n) {
          zone.querySelectorAll(".compter-choix").forEach(function (autre) {
            if (autre !== assiette) autre.classList.add("ecartee");
          });
          assiette.classList.add("choisie");
          pop(660);
          termine({ premier: juste });
          return;
        }
        juste = false;
        phrase(trial.lines.ya[combien - 1], 900).then(function () {
          assiette.classList.add("ecartee");
          return phrase(trial.lines.intro, 700);
        }).then(function () { ferme = false; montrerAssiettes(); relancer(rappel); });
      });
      zone.appendChild(assiette);
    });

    /* La main tape les assiettes l'une après l'autre : « touche une assiette », sans dire laquelle. */
    function montrerAssiettes() {
      cacherMain();
      var jeton = jetonMain;
      var suite = Promise.resolve();
      zone.querySelectorAll(".compter-choix:not(.ecartee)").forEach(function (assiette) {
        suite = suite.then(function () {
          if (jeton !== jetonMain) return null;
          rejouer(assiette, "appelle");
          montrerMain(assiette, "tape");
          return attendre(1300);
        });
      });
      suite.then(function () { if (jeton === jetonMain) cacherMain(); });
    }

    function rappel() { dire(trial.lines.touche); montrerAssiettes(); }

    ferme = false;
    var premiers = jetonMain;
    Promise.race([dire(trial.lines.intro), attendre(1800)]).then(function () {
      if (premiers === jetonMain && !ferme) montrerAssiettes();
    });
    relancer(rappel, RELANCE + 1500);
    return fini.then(function (resultat) { return reussir(resultat, trial.lines.cest); });
  }

  /* --- Déroulé --- */
  var JEUX = { regarde: regarde, repete: repete, donne: donne, montre: montre };

  function essai() {
    trial = session.trials[index];
    ferme = true;
    donnes = [];
    essais = 0;
    aide = false;
    debut = Date.now();
    calmer();
    pick.hidden = true;
    party.hidden = true;
    play.hidden = false;
    scene.className = "compter-scene est-" + session.theme + " mode-" + trial.kind;
    perso.className = "compter-place";
    perso.onclick = null;
    zone.className = "compter-assiette";
    zone.textContent = "";
    reserve.className = "compter-reserve attend";
    reserve.textContent = "";
    montrerBouche(null);
    preparer(trial.lines.intro);
    trial.lines.counts.concat(trial.lines.ya.slice(0, trial.pool)).forEach(preparer);
    ["cest", "bien", "veut", "bravo", "fini", "touche", "recompte"].forEach(function (nom) { preparer(trial.lines[nom]); });
    JEUX[trial.kind]().then(function () {
      index += 1;
      if (index >= session.trials.length) finir();
      else essai();
    });
  }

  function finir() {
    trial = null;
    ferme = true;
    window.ManonEcoute.fermer();
    play.hidden = true;
    party.hidden = false;
    if (window.ManonVoix) window.ManonVoix.say("choix_ecole");
  }

  function charger() {
    // `envoi` : la séance suivante tient compte du dernier résultat.
    return envoi.then(function () {
      return fetch("/compter/api/seance?theme=" + encodeURIComponent(theme)
        + "&prenom=" + encodeURIComponent(prenom), { cache: "no-store" });
    }).then(function (reponse) {
      if (!reponse.ok) throw new Error("seance");
      return reponse.json();
    }).then(function (recue) {
      session = recue;
      index = 0;
      avance.style.width = "0";
      essai();
    });
  }

  function choisir(bouton) {
    if (window.ManonVoix) window.ManonVoix.stop();
    theme = bouton.getAttribute("data-theme");
    prenom = bouton.getAttribute("data-prenom") || "";
    var dessin = bouton.querySelector(".compter-perso");
    perso.replaceChildren(dessin.cloneNode(true));
    partyPerso.replaceChildren(dessin.cloneNode(true));
    charger().catch(function () {
      play.hidden = true;
      pick.hidden = false;
    });
  }

  pick.querySelectorAll(".compter-qui").forEach(function (bouton) {
    bouton.addEventListener("click", function () { choisir(bouton); });
  });

  // Toucher le décor : le personnage redemande.
  scene.addEventListener("click", function () {
    if (ferme || !trial) return;
    rejouer(perso, "saute");
    dire(trial.lines.intro);
  });

  again.addEventListener("click", function () {
    if (window.ManonVoix) window.ManonVoix.stop();
    charger().catch(function () {
      party.hidden = true;
      pick.hidden = false;
    });
  });
})();
