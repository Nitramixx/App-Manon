/* La voix de l'app : accueil, nom du lieu, consignes, réussites.
 *
 * - Une phrase enregistrée par un proche passe en premier ; à plusieurs, ils se relaient.
 * - Sinon les fichiers viennent du catalogue de voix (/api/voix, généré depuis /admin/voix).
 * - Si un fichier manque, le navigateur lit le texte (synthèse vocale).
 * - Un seul son à la fois : une nouvelle phrase coupe la précédente.
 * - La phrase d'entrée passe avant l'audio de la page (histoire, musique…),
 *   qui démarre juste après.
 * - Quand la musique de fond joue (son.js), seules restent les consignes et ce que
 *   Manon demande ; la musique baisse le temps de la phrase.
 * Aucune erreur n'est montrée à l'écran.
 */
(function () {
  if (window.ManonVoix) return;

  var origPlay = HTMLMediaElement.prototype.play;
  var synth = window.speechSynthesis || null;
  var origSpeak = synth ? synth.speak.bind(synth) : null;
  var origCancel = synth ? synth.cancel.bind(synth) : null;

  var LIEUX = [
    [/^\/$/, "accueil"],
    [/^\/jeux\/?$/, "lieu_jeux"],
    [/^\/ecole\/?$/, "lieu_ecole"],
    [/^\/regarder\/?$/, "lieu_regarder"],
    [/^\/photos\/?$/, "lieu_photos"],
    [/^\/music\/?$/, "lieu_musique"],
    [/^\/videos\/?$/, "lieu_videos"],
    [/^\/story_menu\/?$/, "lieu_histoires"],
    [/^\/famille\/?$/, "lieu_famille"],
    [/^\/planning\/?$/, "lieu_calendrier"],
    [/^\/writing\/?$/, "lieu_ecriture"],
    [/^\/compter\/?$/, "lieu_compter_faim"],
    [/^\/puzzle\/play\//, "consigne_puzzle"],
    [/^\/memory\/play\//, "consigne_memory"],
    [/^\/games\/ballons\//, "consigne_ballons"],
    [/^\/games\/solitaire\//, "consigne_cartes"],
    [/^\/games\/tri\//, "consigne_tri"],
    [/^\/games\/voiture\//, "consigne_voiture"],
    [/^\/games\/chat\//, "consigne_chat"]
  ];

  // Phrases dites même quand la musique de fond joue : Manon ne lit pas les consignes.
  var MALGRE_MUSIQUE = /^(consigne_.*|fleches|attention)$/;

  function musiqueJoue() {
    return !!window.ManonSon && window.ManonSon.silence();
  }

  var catalogue = { phrases: {}, prenoms: {}, famille: {} };
  var ready = fetch("/api/voix", { cache: "no-store" })
    .then(function (res) { return res.ok ? res.json() : null; })
    .then(function (data) {
      if (data && typeof data === "object") {
        catalogue.phrases = data.phrases || {};
        catalogue.prenoms = data.prenoms || {};
        catalogue.famille = data.famille || {};
      }
      return catalogue;
    })
    .catch(function () { return catalogue; });

  var mine = typeof WeakSet === "function" ? new WeakSet() : null;
  var token = 0;
  var current = null;

  function frenchVoice() {
    try {
      var voices = synth.getVoices() || [];
      for (var i = 0; i < voices.length; i++) {
        if (/^fr/i.test(voices[i].lang || "")) return voices[i];
      }
    } catch (e) {}
    return null;
  }

  function stop() {
    token++;
    var previous = current;
    current = null;
    if (previous) {
      if (previous.audio) { try { previous.audio.pause(); } catch (e) {} }
      if (previous.speaking && origCancel) { try { origCancel(); } catch (e) {} }
      previous.finish();
    }
  }

  function browserSpeak(text, entry) {
    if (!text || !origSpeak || entry.token !== token) { entry.finish(); return; }
    try {
      var utter = new SpeechSynthesisUtterance(text);
      utter.lang = "fr-FR";
      utter.rate = 0.9;
      var voice = frenchVoice();
      if (voice) utter.voice = voice;
      utter.onend = entry.finish;
      utter.onerror = entry.finish;
      entry.speaking = true;
      origSpeak(utter);
    } catch (e) {
      entry.finish();
    }
  }

  function retryOnTouch(entry, run) {
    var timer = null;
    function onTouch() {
      document.removeEventListener("pointerdown", onTouch, true);
      clearTimeout(timer);
      if (entry.token === token) run(); else entry.finish();
    }
    document.addEventListener("pointerdown", onTouch, true);
    timer = setTimeout(function () {
      document.removeEventListener("pointerdown", onTouch, true);
      entry.finish();
    }, 10000);
  }

  function playLine(line) {
    stop();
    var myToken = token;
    return new Promise(function (resolve) {
      var done = false;
      var remonter = window.ManonSon ? window.ManonSon.voix() : function () {};
      var entry = {
        token: myToken,
        audio: null,
        speaking: false,
        finish: function () {
          if (done) return;
          done = true;
          clearTimeout(safety);
          remonter();
          if (current === entry) current = null;
          resolve();
        }
      };
      // Le message vocal d'un proche peut être long : il annonce sa durée (en secondes).
      var safety = setTimeout(entry.finish, 12000 + 1000 * ((line && line.duree) || 0));
      current = entry;
      var text = line && line.text ? String(line.text) : "";
      if (!line || !line.url) { browserSpeak(text, entry); return; }
      var audio = new Audio(line.url);
      if (mine) mine.add(audio);
      entry.audio = audio;
      audio.onended = entry.finish;
      audio.onerror = function () {
        if (entry.token === token) browserSpeak(text, entry); else entry.finish();
      };
      origPlay.call(audio).catch(function (err) {
        if (entry.token !== token) { entry.finish(); return; }
        if (err && err.name === "NotAllowedError") {
          retryOnTouch(entry, function () { origPlay.call(audio).catch(entry.finish); });
        } else {
          browserSpeak(text, entry);
        }
      });
    });
  }

  /* La phrase dite par un proche. `noms` : seulement ces personnes. */
  var dernierProche = "";
  function ligneProche(id, noms) {
    var voix = (catalogue.famille[id] || []).filter(function (v) { return !noms || noms.indexOf(v.prenom) !== -1; });
    if (!voix.length) return null;
    var autres = voix.filter(function (v) { return v.prenom !== dernierProche; });
    if (autres.length) voix = autres;
    var choisie = voix[Math.floor(Math.random() * voix.length)];
    dernierProche = choisie.prenom;
    return { url: choisie.url, text: (catalogue.phrases[id] || {}).text || "" };
  }

  function aProche(id) {
    return !!(catalogue.famille[id] || []).length;
  }

  /* `noms` : une carte montre Papa, Mamie ne doit pas dire « Coucou ! » à sa place. */
  function say(id, fallbackText, demandee, noms) {
    return ready.then(function () {
      if (!demandee && musiqueJoue() && !MALGRE_MUSIQUE.test(id)) return;
      var line = ligneProche(id, noms) || catalogue.phrases[id] || null;
      if (!line) line = { url: null, text: fallbackText || "" };
      return playLine(line);
    });
  }

  function sayText(text) {
    return playLine({ url: null, text: text });
  }

  /* Un petit mot sans importance : seulement par un proche, et jamais par-dessus une phrase. */
  function glisser(id) {
    if (!current && aProche(id)) say(id);
  }

  /* Fin d'une partie ou d'un mot : « Bravo Manon ! », ou ce que les proches ont enregistré. */
  function feliciter(demandee) {
    return ready.then(function () {
      var ids = ["bravo", "super", "reussi", "youpi", "waouh"].filter(aProche);
      return say(ids.length ? ids[Math.floor(Math.random() * ids.length)] : "bravo", "", demandee);
    });
  }

  /* Cette personne, et personne d'autre. Rien si elle n'a pas enregistré la phrase. */
  function sayPersonne(prenom, id) {
    return ready.then(function () {
      var line = ligneProche(id, [prenom]);
      return line ? playLine(line) : undefined;
    });
  }

  /* Prénom sur une photo : son fichier s'il existe, sinon la phrase de repli. */
  function sayPrenom(prenom, fallbackId) {
    return ready.then(function () {
      var entry = prenom ? catalogue.prenoms[prenom] : null;
      if (entry && entry.url) return playLine(entry);
      return say(fallbackId || "coucou", "", true, [prenom]);
    });
  }

  function hasPrenom(prenom) {
    var entry = prenom ? catalogue.prenoms[prenom] : null;
    return !!(entry && entry.url);
  }

  /* Pendant la phrase d'entrée, l'audio de la page attend son tour. */
  function holdPageAudio(until) {
    var waiting = [];
    var speeches = [];
    var holding = true;

    function isMine(el) { return mine && mine.has(el); }

    HTMLMediaElement.prototype.play = function () {
      if (!holding || isMine(this)) return origPlay.apply(this, arguments);
      var el = this;
      return new Promise(function (resolve, reject) {
        waiting.push(function () { origPlay.call(el).then(resolve, reject); });
      });
    };
    if (synth) {
      synth.speak = function (utter) {
        if (!holding) return origSpeak(utter);
        speeches.push(utter);
      };
    }
    function onPlay(ev) {
      var el = ev.target;
      if (!holding || !el || isMine(el) || !(el instanceof HTMLMediaElement)) return;
      try { el.pause(); } catch (e) {}
      waiting.push(function () { origPlay.call(el).catch(function () {}); });
    }
    document.addEventListener("play", onPlay, true);

    function release() {
      if (!holding) return;
      holding = false;
      HTMLMediaElement.prototype.play = origPlay;
      if (synth) synth.speak = origSpeak;
      document.removeEventListener("play", onPlay, true);
      waiting.splice(0).forEach(function (run) { try { run(); } catch (e) {} });
      speeches.splice(0).forEach(function (utter) { try { origSpeak(utter); } catch (e) {} });
    }
    until.then(release, release);
    setTimeout(release, 9000);
  }

  function entryPhrase() {
    var path = location.pathname || "/";
    for (var i = 0; i < LIEUX.length; i++) {
      if (LIEUX[i][0].test(path)) return LIEUX[i][1];
    }
    return null;
  }

  function calendrierDejaDit() {
    try {
      if (sessionStorage.getItem("manon_calendrier") === "1") return true;
      sessionStorage.setItem("manon_calendrier", "1");
    } catch (e) {}
    return false;
  }

  function nomTuile(tile) {
    var phrase = String(tile.getAttribute("data-dire") || "").trim();
    if (phrase) return phrase;
    var label = tile.querySelector("span:not(.icon)");
    var name = label ? String(label.textContent || "").replace(/\s+/g, " ").trim() : "";
    if (!name) name = String(tile.getAttribute("aria-label") || "").trim();
    if (!name) return "";
    return name.charAt(0).toUpperCase() + name.slice(1).toLowerCase();
  }

  function ecouterTuiles() {
    var tiles = document.querySelectorAll("a.card-link, a.agenda-bandeau");
    for (var i = 0; i < tiles.length; i++) {
      (function (tile) {
        var spoken = nomTuile(tile);
        if (!spoken) return;
        var hover = null;
        tile.addEventListener("pointerenter", function (event) {
          if (event.pointerType === "touch") return;
          clearTimeout(hover);
          hover = setTimeout(function () { if (!musiqueJoue()) sayText(spoken); }, 220);
        });
        tile.addEventListener("pointerleave", function () { clearTimeout(hover); });
        tile.addEventListener("click", function (event) {
          if (event.pointerType !== "touch") return;
          if (tile.getAttribute("data-dit") === "1") {
            tile.removeAttribute("data-dit");
            return;
          }
          event.preventDefault();
          tile.setAttribute("data-dit", "1");
          sayText(spoken);
        });
      })(tiles[i]);
    }
  }

  function welcomeId() {
    try {
      if (sessionStorage.getItem("manon_bienvenue") === "1") return "accueil_retour";
      sessionStorage.setItem("manon_bienvenue", "1");
    } catch (e) {}
    return "accueil_bienvenue";
  }

  var entree = entryPhrase();
  var entreeFinie = Promise.resolve();
  if (entree === "lieu_calendrier" && calendrierDejaDit()) entree = null;
  if (entree && document.documentElement.getAttribute("data-voix-entree") !== "non") {
    var id = entree === "accueil" ? welcomeId() : entree;
    entreeFinie = say(id);
    holdPageAudio(entreeFinie);
  }

  window.ManonVoix = {
    ready: ready,
    entree: entreeFinie,
    say: function (id, fallbackText) { return say(id, fallbackText); },
    sayParmi: function (noms, id) { return say(id, "", false, noms); },
    sayPersonne: sayPersonne,
    feliciter: feliciter,
    glisser: glisser,
    aProche: aProche,
    sayText: sayText,
    sayPrenom: sayPrenom,
    play: playLine,
    hasPrenom: hasPrenom,
    stop: stop
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", ecouterTuiles);
  } else {
    ecouterTuiles();
  }
})();
