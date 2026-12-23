(function () {
  var stage = document.getElementById("writing-stage");
  var category = (stage && stage.getAttribute("data-category")) || "Tout";
  var tour = null;
  var index = 0;
  var erreurs = 0;
  var misses = 0;
  var aide = false;
  var started = 0;
  var busy = false;
  var audioCtx = null;
  var currentAudio = null;
  // Une séance : 5 mots, puis « encore » ou « compter ».
  var MOTS_PAR_SEANCE = 5;
  var motsFaits = 0;
  var fin = document.getElementById("ecriture-fin");
  var encore = document.getElementById("ecriture-encore");
  var tourSuivant = null;

  var picture = document.getElementById("picture");
  var model = document.getElementById("model");
  var slots = document.getElementById("slots");
  var tools = document.getElementById("tools");
  var tiles = document.getElementById("tiles");
  var party = document.getElementById("party");
  var partyWord = document.getElementById("party-word");
  var partyExtra = document.getElementById("party-extra");

  function tone(freq, duration, type) {
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!audioCtx) audioCtx = new Ctx();
      if (audioCtx.state === "suspended") audioCtx.resume();
      var osc = audioCtx.createOscillator();
      var gain = audioCtx.createGain();
      osc.type = type || "sine";
      osc.frequency.value = freq;
      gain.gain.value = 0.08;
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.start();
      gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + duration);
      osc.stop(audioCtx.currentTime + duration);
    } catch (e) {}
  }

  function chime() {
    tone(523, 0.12, "sine");
    setTimeout(function () { tone(784, 0.16, "sine"); }, 90);
  }

  function neutral() {
    tone(196, 0.14, "triangle");
  }

  function speak(text) {
    return new Promise(function (resolve) {
      if (!text || !window.speechSynthesis) {
        resolve();
        return;
      }
      try { window.speechSynthesis.cancel(); } catch (e) {}
      var utter = new SpeechSynthesisUtterance(text);
      utter.lang = "fr-FR";
      utter.rate = 0.9;
      try {
        var voices = window.speechSynthesis.getVoices() || [];
        var french = voices.filter(function (voice) {
          return voice.lang && voice.lang.toLowerCase().indexOf("fr") === 0;
        })[0];
        if (french) utter.voice = french;
      } catch (e) {}
      var done = false;
      function finish() {
        if (done) return;
        done = true;
        resolve();
      }
      utter.onend = finish;
      utter.onerror = finish;
      try { window.speechSynthesis.speak(utter); } catch (e) { finish(); return; }
      setTimeout(finish, 4500);
    });
  }

  var felicite = false;   // un proche dit « Super ! » : la lettre suivante le coupe

  function playClip(url, fallback) {
    if (felicite) {
      felicite = false;
      window.ManonVoix.stop();
    }
    if (currentAudio) {
      try { currentAudio.pause(); } catch (e) {}
      currentAudio = null;
    }
    if (!url) return speak(fallback);
    return new Promise(function (resolve) {
      var audio = new Audio(url);
      currentAudio = audio;
      function finish() {
        if (currentAudio === audio) currentAudio = null;
        resolve();
      }
      audio.onended = finish;
      audio.onerror = function () { speak(fallback).then(finish); };
      audio.play().catch(function () { speak(fallback).then(finish); });
    });
  }

  function speechLetter(letter) {
    return (tour.speech.letters && tour.speech.letters[letter]) || letter;
  }

  function playLetter(letter) {
    var url = tour.audio.letters ? tour.audio.letters[letter] : null;
    return playClip(url, speechLetter(letter));
  }

  // Lettre touchée : « C'est un B. » (jamais la consigne « Il faut un … »).
  function shouldTap(correct) {
    // Réponse d'un serveur pas encore redémarré (pas de tap_when) : silence plutôt que l'ancien son.
    var when = tour.audio.tap_when || "never";
    if (when === "never") return false;
    if (when === "copy_correct") return correct && tour.dictate === "none";
    return true;
  }

  function playTap(letter) {
    var url = tour.audio.taps ? tour.audio.taps[letter] : null;
    return playClip(url, speechLetter(letter));
  }

  // Consigne après le retour : attendre la fin du son touché pour ne pas le couper.
  var promptToken = 0;
  function promptAfter(clip, delay) {
    var token = ++promptToken;
    var at = index;
    Promise.resolve(clip).then(function () {
      setTimeout(function () {
        if (token === promptToken && tour && index === at) playLetter(expected());
      }, delay);
    });
  }

  function playWord() {
    return playClip(tour.audio.word, tour.speech.word || tour.mot);
  }

  function playPhrase(id) {
    var text = (tour.speech.phrases && tour.speech.phrases[id]) || "";
    var url = tour.audio.phrases ? tour.audio.phrases[id] : null;
    return playClip(url, text);
  }

  function expected() {
    return tour.positions[index].expected;
  }

  function renderPicture() {
    var image = tour.image || "⭐";
    picture.textContent = "";
    if (typeof image === "string" && image.indexOf(".") !== -1) {
      var src = image.charAt(0) === "/" ? image : ("/static/" + image.replace(/^static\//, ""));
      var img = document.createElement("img");
      img.src = src;
      img.alt = "";
      img.onerror = function () {
        picture.textContent = "⭐";
      };
      picture.appendChild(img);
    } else {
      picture.textContent = image;
    }
  }

  function renderModel() {
    model.innerHTML = "";
    if (!tour.show_model) {
      model.hidden = true;
      return;
    }
    model.hidden = false;
    tour.letters.forEach(function (letter, position) {
      var span = document.createElement("span");
      span.textContent = letter;
      if (tour.highlight_expected && position === index) span.className = "now";
      model.appendChild(span);
    });
  }

  function renderSlots() {
    slots.innerHTML = "";
    tour.letters.forEach(function (letter, position) {
      var slot = document.createElement("div");
      slot.className = "writing-slot" + (position < index ? " filled" : "");
      slot.textContent = position < index ? letter : "";
      slots.appendChild(slot);
    });
  }

  function renderTools() {
    tools.innerHTML = "";
    if (tour.dictate === "word") {
      tools.appendChild(speaker("LE MOT", "ecriture-ecouter-mot", playWord));
      tools.appendChild(speaker("LA LETTRE", "ecriture-ecouter-lettre", function () {
        return playLetter(expected());
      }));
      return;
    }
    var label = tour.dictate === "letter" ? "LA LETTRE" : "LE MOT";
    var action = tour.dictate === "letter"
      ? function () { return playLetter(expected()); }
      : playWord;
    tools.appendChild(speaker(label, "ecriture-ecouter", action));
  }

  function speaker(label, logId, action) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "writing-speaker";
    button.textContent = label;
    button.setAttribute("data-log-id", logId);
    button.addEventListener("click", function () {
      if (busy) return;
      action();
    });
    return button;
  }

  function renderTiles() {
    tiles.innerHTML = "";
    var choices = tour.positions[index].tiles;
    choices.forEach(function (letter) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "writing-tile";
      button.textContent = letter;
      button.dataset.letter = letter;
      button.setAttribute("data-log-id", "lettre-" + letter);
      button.addEventListener("click", function () { tryLetter(letter, button); });
      tiles.appendChild(button);
    });
  }

  function render() {
    renderPicture();
    renderModel();
    renderSlots();
    renderTools();
    renderTiles();
  }

  function greet() {
    if (tour.dictate === "letter") playLetter(expected());
    else playWord();
  }

  function markHelp() {
    var buttons = tiles.querySelectorAll(".writing-tile");
    buttons.forEach(function (item) {
      item.classList.toggle("help", item.dataset.letter === expected());
    });
  }

  function tryLetter(letter, button) {
    if (busy || !tour) return;
    letter = String(letter || "").toUpperCase();
    if (!letter) return;
    if (!button) {
      button = tiles.querySelector('.writing-tile[data-letter="' + letter + '"]');
    }
    var correct = letter === expected();
    var tap = shouldTap(correct) ? playTap(letter) : Promise.resolve();
    if (correct) {
      chime();
      index += 1;
      misses = 0;
      if (index >= tour.letters.length) {
        renderSlots();
        finishWord(tap);
        return;
      }
      render();
      if (tour.dictate === "letter") promptAfter(tap, 250);
      return;
    }
    erreurs += 1;
    misses += 1;
    if (button) {
      button.classList.remove("wiggle");
      void button.offsetWidth;
      button.classList.add("wiggle");
    }
    setTimeout(neutral, 180);
    promptAfter(tap, 300);
    if (misses >= 2) {
      aide = true;
      markHelp();
    }
  }

  function encouragement() {
    if (window.ManonVoix && ["bravo", "super", "reussi", "youpi", "waouh"].some(window.ManonVoix.aProche)) {
      felicite = true;
      window.ManonVoix.feliciter(true);
      return;
    }
    var ids = ["bravo", "super", "reussi"];
    playPhrase(ids[Math.floor(Math.random() * ids.length)]);
  }

  function finishWord(afterSound) {
    if (busy) return;
    busy = true;
    var duree = Math.round((Date.now() - started) / 100) / 10;
    if (window.ManonLog) {
      window.ManonLog.event("mot_tentative", {
        mot: tour.mot,
        palier: tour.palier,
        erreurs: erreurs,
        aide: aide,
        duree: duree
      });
    }
    motsFaits += 1;
    partyWord.textContent = tour.mot;
    partyExtra.textContent = "";
    party.classList.remove("up");
    party.hidden = false;
    // La dernière lettre finit, puis le mot, puis le bravo : aucun son n'en coupe un autre.
    Promise.resolve(afterSound)
      .then(function () { return playWord(); })
      .then(function () {
        setTimeout(function () { encouragement(); }, 250);
      });

    fetch("/writing/api/resultat/" + encodeURIComponent(category), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mot: tour.mot,
        erreurs: erreurs,
        aide: aide,
        duree: duree
      })
    }).then(function (res) { return res.json(); }).then(function (body) {
      if (body && body.promoted) {
        party.classList.add("up");
        partyExtra.textContent = "BRAVO";
      }
      setTimeout(function () { suite(body && body.tour); }, 2300);
    }).catch(function () {
      fetch("/writing/api/tour/" + encodeURIComponent(category)).then(function (res) { return res.json(); }).then(function (next) {
        setTimeout(function () { suite(next); }, 2300);
      }).catch(function () {
        setTimeout(function () { busy = false; party.hidden = true; }, 2300);
      });
    });
  }

  function suite(next) {
    if (!fin || !encore || !next || !next.letters || motsFaits < MOTS_PAR_SEANCE) {
      startTour(next);
      return;
    }
    // `busy` reste vrai : le clavier ne tape rien derrière les deux choix.
    tourSuivant = next;
    motsFaits = 0;
    party.hidden = true;
    fin.hidden = false;
    playPhrase("choix_ecole");
  }

  function startTour(next) {
    if (!next || !next.letters) {
      busy = false;
      party.hidden = true;
      return;
    }
    tour = next;
    index = 0;
    erreurs = 0;
    misses = 0;
    aide = false;
    started = Date.now();
    busy = false;
    party.hidden = true;
    render();
    greet();
  }

  if (encore) {
    encore.addEventListener("click", function () {
      if (!tourSuivant) return;
      var next = tourSuivant;
      tourSuivant = null;
      fin.hidden = true;
      startTour(next);
    });
  }

  document.addEventListener("keydown", function (ev) {
    if (busy || !tour) return;
    if (ev.ctrlKey || ev.altKey || ev.metaKey) return;
    var key = ev.key || "";
    if (key.length !== 1) return;
    var letter = key.toUpperCase();
    if (!/[A-ZÀÂÄÆÇÉÈÊËÎÏÔŒÙÛÜŸ]/.test(letter)) return;
    ev.preventDefault();
    tryLetter(letter);
  });

  fetch("/writing/api/tour/" + encodeURIComponent(category))
    .then(function (res) { return res.json(); })
    .then(startTour)
    .catch(function () {});
})();
