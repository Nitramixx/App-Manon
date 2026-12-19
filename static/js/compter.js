/* Compter : une image, une phrase. Rien à lire. */
(function () {
  var pick = document.getElementById("compter-pick");
  var play = document.getElementById("compter-play");
  var party = document.getElementById("compter-party");
  var pile = document.getElementById("compter-pile");
  var basket = document.getElementById("compter-basket");
  var slots = document.getElementById("compter-slots");
  var done = document.getElementById("compter-done");
  var again = document.getElementById("compter-again");
  var partyFaces = document.getElementById("compter-party-faces");
  var cue = document.getElementById("compter-cue");
  if (!pick || !play || !pile) return;

  var session = null;
  var theme = "ballons";
  var index = 0;
  var trial = null;
  var help = false;
  var placed = 0;
  var started = 0;
  var idle = null;
  var currentAudio = null;
  var moveToken = 0;
  var said = Promise.resolve();
  var chosenVoice = null;
  var lookTimer = null;
  var GAP_AFTER = 700;
  var GAP_TRIAL = 1100;

  function setCue(mode) {
    var listeningNow = mode === "listen";
    if (cue) {
      cue.hidden = !listeningNow;
      cue.className = "compter-cue is-" + (listeningNow ? "listen" : "touch");
    }
    if (play) play.classList.toggle("is-listening", listeningNow);
  }

  function gap(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  function clearLook() {
    if (lookTimer) {
      clearTimeout(lookTimer);
      lookTimer = null;
    }
  }

  function voiceScore(voice) {
    var name = (voice.name || "").toLowerCase();
    var lang = (voice.lang || "").toLowerCase();
    if (lang.indexOf("fr") !== 0) return -1;
    var score = lang.indexOf("fr-fr") === 0 ? 5 : 1;
    if (name.indexOf("natural") >= 0 || name.indexOf("neural") >= 0 || name.indexOf("online") >= 0) score += 20;
    if (name.indexOf("google") >= 0) score += 12;
    if (name.indexOf("hortense") >= 0 || name.indexOf("denise") >= 0 || name.indexOf("julie") >= 0 || name.indexOf("amelie") >= 0 || name.indexOf("amélie") >= 0) score += 8;
    if (name.indexOf("paul") >= 0) score -= 4;
    return score;
  }

  function pickVoice() {
    try {
      var voices = window.speechSynthesis.getVoices() || [];
      var best = null;
      var bestScore = -1;
      for (var i = 0; i < voices.length; i++) {
        var score = voiceScore(voices[i]);
        if (score > bestScore) {
          bestScore = score;
          best = voices[i];
        }
      }
      if (best) chosenVoice = best;
    } catch (e) {}
  }

  if (window.speechSynthesis) {
    pickVoice();
    window.speechSynthesis.onvoiceschanged = pickVoice;
  }

  function unlock() {
    try {
      var utter = new SpeechSynthesisUtterance(" ");
      utter.volume = 0;
      utter.lang = "fr-FR";
      window.speechSynthesis.speak(utter);
    } catch (e) {}
  }

  function speak(text) {
    return new Promise(function (resolve) {
      if (!text || !window.speechSynthesis) {
        resolve();
        return;
      }
      var utter = new SpeechSynthesisUtterance(text);
      utter.lang = "fr-FR";
      utter.rate = 0.8;
      utter.pitch = 1;
      if (chosenVoice) utter.voice = chosenVoice;
      var finished = false;
      var startedSpeak = false;
      function finish() {
        if (finished) return;
        finished = true;
        resolve();
      }
      utter.onstart = function () { startedSpeak = true; };
      utter.onend = finish;
      utter.onerror = finish;
      try { window.speechSynthesis.speak(utter); } catch (e) { finish(); return; }
      setTimeout(function () {
        if (startedSpeak || finished) return;
        try { window.speechSynthesis.cancel(); } catch (e) {}
        finish();
      }, 2200);
      setTimeout(function () {
        if (finished) return;
        try { window.speechSynthesis.cancel(); } catch (e) {}
        finish();
      }, 8000);
    });
  }

  function resetSpeech() {
    try { window.speechSynthesis.cancel(); } catch (e) {}
    if (currentAudio) {
      try { currentAudio.pause(); } catch (err) {}
      currentAudio = null;
    }
    said = Promise.resolve();
  }

  function say(line) {
    if (!line || !line.text) return said;
    var run = said.then(function () {
      return playLine(line);
    }).then(function () {
      return gap(GAP_AFTER);
    });
    said = run.catch(function () {});
    return run;
  }

  function playLine(line) {
    if (currentAudio) {
      try { currentAudio.pause(); } catch (e) {}
      currentAudio = null;
    }
    if (!line || !line.url) return speak(line && line.text);
    return new Promise(function (resolve) {
      var audio = new Audio(line.url);
      currentAudio = audio;
      function finish() {
        if (currentAudio === audio) currentAudio = null;
        resolve();
      }
      audio.onended = finish;
      audio.onerror = function () { speak(line.text).then(finish); };
      audio.play().catch(function () { speak(line.text).then(finish); });
    });
  }

  function clearIdle() {
    if (idle) {
      clearTimeout(idle);
      idle = null;
    }
  }

  function makeObject(face, tag) {
    var button = document.createElement(tag || "button");
    if (button.tagName === "BUTTON") button.type = "button";
    button.className = "compter-object";
    button.setAttribute("data-log-id", "compter-objet");
    if (face && face.kind === "photo" && face.src) {
      var img = document.createElement("img");
      img.src = face.src;
      img.alt = "";
      img.draggable = false;
      img.addEventListener("error", function () {
        img.remove();
        button.textContent = (face && face.emoji) || "🎈";
      });
      button.appendChild(img);
    } else {
      button.textContent = (face && face.emoji) || "🎈";
    }
    return button;
  }

  function markNext() {
    var all = pile.querySelectorAll(".compter-object");
    for (var i = 0; i < all.length; i++) all[i].classList.remove("is-next");
    var ready = !!(trial && trial.kind === "donne" && placed >= trial.n);
    if (done) done.classList.toggle("is-ready", ready);
    if (!trial || trial.kind === "voir" || ready) return;
    if (!(trial.prompt || trial.kind === "compter")) return;
    var next = pile.querySelector(".compter-object:not([disabled])");
    if (next) next.classList.add("is-next");
  }

  function armIdle() {
    clearIdle();
    if (!trial || trial.kind !== "compter") return;
    idle = setTimeout(function () {
      markNext();
      idle = setTimeout(function () {
        if (listening()) {
          armIdle();
          return;
        }
        var next = pile.querySelector(".compter-object:not([disabled])");
        if (!next) return;
        help = true;
        land(next);
      }, 8000);
    }, 8000);
  }

  function resetBasket() {
    var nodes = slots.querySelectorAll(".compter-object");
    for (var i = 0; i < nodes.length; i++) {
      nodes[i].disabled = false;
      nodes[i].classList.remove("is-in");
      pile.appendChild(nodes[i]);
    }
    var ghosts = slots.querySelectorAll(".compter-ghost");
    for (var g = 0; g < ghosts.length; g++) ghosts[g].classList.remove("filled");
    placed = 0;
    markNext();
  }

  function showVoir() {
    basket.hidden = true;
    done.hidden = true;
    var button = document.createElement("button");
    button.type = "button";
    button.className = "compter-look";
    button.setAttribute("data-log-id", "compter-voir");
    for (var i = 0; i < trial.n; i++) {
      button.appendChild(makeObject(trial.face, "span"));
    }
    button.addEventListener("click", function () {
      if (listening() || !trial || trial.closed) return;
      clearLook();
      setCue("listen");
      say(trial.lines.bravo).then(function () {
        complete(true, false);
      });
    });
    pile.appendChild(button);
  }

  function showMove() {
    done.hidden = true;
    if (trial.prompt && trial.kind === "donne") {
      for (var g = 0; g < trial.n; g++) {
        var ghost = document.createElement("div");
        ghost.className = "compter-ghost";
        slots.appendChild(ghost);
      }
    }
    for (var i = 0; i < trial.pool; i++) {
      var object = makeObject(trial.face);
      object.addEventListener("click", function (event) {
        land(event.currentTarget);
      });
      pile.appendChild(object);
    }
    markNext();
  }

  function listening() {
    return play.classList.contains("is-listening");
  }

  function land(object) {
    if (listening() || !trial || trial.closed || !object || object.disabled) return;
    if (trial.kind === "compter" && placed >= trial.n) return;
    var openGhosts = slots.querySelectorAll(".compter-ghost:not(.filled)");
    if (trial.prompt && trial.kind === "donne" && openGhosts.length === 0) {
      help = true;
      object.classList.remove("wiggle");
      void object.offsetWidth;
      object.classList.add("wiggle");
      return;
    }
    clearIdle();
    object.disabled = true;
    object.classList.add("is-in");
    object.classList.remove("is-next");
    object.classList.remove("just-landed");
    void object.offsetWidth;
    object.classList.add("just-landed");
    basket.classList.remove("boop");
    void basket.offsetWidth;
    basket.classList.add("boop");
    if (openGhosts.length) openGhosts[0].classList.add("filled");
    var firstGhost = slots.querySelector(".compter-ghost");
    if (firstGhost) slots.insertBefore(object, firstGhost);
    else slots.appendChild(object);
    placed += 1;
    var token = moveToken;
    markNext();
    if (trial.kind === "compter" || trial.kind === "donne") {
      var line = trial.lines.counts[placed - 1];
      var spoken = say(line);
      if (trial.kind === "compter" && placed >= trial.n) {
        setCue("listen");
        spoken.then(function () {
          if (token !== moveToken) return null;
          return say(trial.lines.bien);
        }).then(function () {
          if (token !== moveToken) return null;
          return say(trial.lines.bravo);
        }).then(function () {
          if (token !== moveToken) return;
          complete(true, help);
        });
        return;
      }
      if (trial.kind === "donne" && trial.prompt && placed === trial.n) {
        done.hidden = false;
        markNext();
      }
      if (trial.kind === "compter") armIdle();
      return;
    }
  }

  function onDone() {
    if (listening() || !trial || trial.kind !== "donne" || done.hidden) return;
    var token = moveToken;
    if (placed === trial.n) {
      setCue("listen");
      say(trial.lines.bravo).then(function () {
        if (token !== moveToken) return null;
        return say(trial.lines.bien);
      }).then(function () {
        if (token !== moveToken) return;
        complete(true, help || !!trial.prompt);
      });
      return;
    }
    help = true;
    if (placed > trial.n) resetBasket();
    setCue("listen");
    say(trial.lines.encore).then(function () {
      if (token !== moveToken) return;
      setCue("touch");
      if (!trial.prompt) done.hidden = false;
      markNext();
    });
  }

  function complete(success, aide) {
    if (!trial || trial.closed) return;
    trial.closed = true;
    clearIdle();
    clearLook();
    var payload = {
      n: trial.n,
      kind: trial.kind,
      success: !!success,
      aide: !!aide,
      review: !!trial.review,
      duree: (Date.now() - started) / 1000
    };
    fetch("/compter/api/resultat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    }).catch(function () {}).then(function () {
      index += 1;
      if (!session || index >= session.trials.length) showParty();
      else runTrial();
    });
  }

  function runTrial() {
    moveToken += 1;
    var token = moveToken;
    resetSpeech();
    clearLook();
    trial = session.trials[index];
    help = false;
    placed = 0;
    started = Date.now();
    clearIdle();
    pile.innerHTML = "";
    slots.innerHTML = "";
    done.hidden = true;
    basket.hidden = true;
    pile.hidden = true;
    play.hidden = false;
    party.hidden = true;
    pick.hidden = true;
    setCue("listen");
    if (trial.kind === "voir") showVoir();
    else showMove();
    gap(index === 0 ? 350 : GAP_TRIAL).then(function () {
      if (token !== moveToken || !trial) return null;
      return say(trial.lines.intro);
    }).then(function () {
      if (token !== moveToken || !trial) return;
      pile.hidden = false;
      if (trial.kind !== "voir") basket.hidden = false;
      setCue("touch");
      if (trial.kind === "donne" && !trial.prompt) done.hidden = false;
      markNext();
      if (trial.kind === "compter") armIdle();
      if (trial.kind === "voir") {
        lookTimer = setTimeout(function () {
          if (token !== moveToken) return;
          say(trial.lines.bravo).then(function () {
            if (token !== moveToken) return;
            complete(true, false);
          });
        }, 1600 + trial.n * 500);
      }
    });
  }

  function showParty() {
    clearIdle();
    trial = null;
    play.hidden = true;
    party.hidden = false;
    partyFaces.innerHTML = "";
    if (!session || !session.trials.length) return;
    var last = session.trials[session.trials.length - 1];
    for (var i = 0; i < last.n; i++) {
      partyFaces.appendChild(makeObject(last.face, "span"));
    }
    if (window.ManonVoix) window.ManonVoix.say("choix_ecole");
  }

  function begin() {
    index = 0;
    party.hidden = true;
    runTrial();
  }

  function load() {
    return fetch("/compter/api/seance?theme=" + encodeURIComponent(theme))
      .then(function (response) {
        if (!response.ok) throw new Error("seance");
        return response.json();
      })
      .then(function (body) {
        session = body;
        begin();
      });
  }

  function choose(button) {
    theme = button.getAttribute("data-theme") || "ballons";
    unlock();
    var buttons = pick.querySelectorAll("button");
    for (var i = 0; i < buttons.length; i++) buttons[i].disabled = true;
    load().catch(function () {
      pick.hidden = false;
      play.hidden = true;
    }).then(function () {
      for (var i = 0; i < buttons.length; i++) buttons[i].disabled = false;
    });
  }

  var themes = pick.querySelectorAll(".compter-theme");
  for (var t = 0; t < themes.length; t++) {
    themes[t].addEventListener("click", function (event) {
      choose(event.currentTarget);
    });
  }
  done.addEventListener("click", onDone);
  again.addEventListener("click", function () {
    unlock();
    load().catch(function () {
      party.hidden = true;
      pick.hidden = false;
    });
  });
})();
