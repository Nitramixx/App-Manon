(function () {
  var lines = Array.prototype.slice.call(document.querySelectorAll(".take-line"));
  if (!lines.length) return;

  var promptEl = document.getElementById("take-prompt");
  var kindEl = document.getElementById("take-kind");
  var timerEl = document.getElementById("take-timer");
  var startBtn = document.getElementById("take-start");
  var stopBtn = document.getElementById("take-stop");
  var saveBtn = document.getElementById("take-save");
  var nextBtn = document.getElementById("take-next");
  var preview = document.getElementById("take-preview");
  var caption = document.getElementById("take-caption");
  var statusEl = document.getElementById("take-status");
  var progressEl = document.getElementById("take-progress");
  var onlyMissing = document.getElementById("take-only-missing");
  var searchEl = document.getElementById("take-search");
  var current = null;
  var blob = null;
  var blobUrl = "";
  var stream = null;
  var audioCtx = null;
  var source = null;
  var processor = null;
  var chunks = [];
  var sampleRate = 44100;
  var startedAt = 0;
  var tick = null;
  var saving = false;
  var MAX_MS = 8000;

  function setStatus(text, isError) {
    statusEl.textContent = text || "";
    statusEl.classList.toggle("is-error", !!isError);
  }

  function setTimer(ms) {
    timerEl.textContent = (ms / 1000).toFixed(1).replace(".", ",") + " s";
  }

  function encodeWav(samples, rate) {
    var buffer = new ArrayBuffer(44 + samples.length * 2);
    var view = new DataView(buffer);
    function writeString(offset, text) {
      for (var i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
    }
    writeString(0, "RIFF");
    view.setUint32(4, 36 + samples.length * 2, true);
    writeString(8, "WAVE");
    writeString(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, rate, true);
    view.setUint32(28, rate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeString(36, "data");
    view.setUint32(40, samples.length * 2, true);
    var offset = 44;
    for (var i = 0; i < samples.length; i++, offset += 2) {
      var sample = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  function mergeChunks(parts) {
    var length = 0;
    parts.forEach(function (part) { length += part.length; });
    var merged = new Float32Array(length);
    var offset = 0;
    parts.forEach(function (part) {
      merged.set(part, offset);
      offset += part.length;
    });
    return merged;
  }

  function showPreview(url, text) {
    preview.src = url;
    preview.hidden = !url;
    caption.hidden = !text;
    caption.textContent = text || "";
  }

  function clearBlob() {
    blob = null;
    if (blobUrl) URL.revokeObjectURL(blobUrl);
    blobUrl = "";
    saveBtn.disabled = true;
  }

  function select(line) {
    if (processor) stop();
    current = line;
    lines.forEach(function (item) { item.classList.toggle("is-current", item === line); });
    promptEl.textContent = line.getAttribute("data-prompt") || "";
    kindEl.textContent = line.getAttribute("data-group") || "";
    clearBlob();
    setTimer(0);
    setStatus("");
    var url = line.getAttribute("data-url") || "";
    if (url) {
      var mine = line.getAttribute("data-manual") === "1";
      showPreview(url, mine ? "Ta prise" : "Voix automatique, à remplacer");
    } else {
      showPreview("", "");
    }
    line.scrollIntoView({ block: "nearest" });
  }

  function nextMissing(from) {
    var start = from ? lines.indexOf(from) + 1 : 0;
    var visible = lines.filter(function (line) { return line.offsetParent !== null || line === current; });
    for (var i = 0; i < lines.length; i++) {
      var line = lines[(start + i) % lines.length];
      if (line.getAttribute("data-done") === "1") continue;
      if (line.classList.contains("is-hidden")) continue;
      var group = line.closest(".take-group");
      if (group && group.classList.contains("is-hidden")) continue;
      if (onlyMissing.checked && line.classList.contains("is-done")) continue;
      return line;
    }
    return visible[0] || lines[0];
  }

  function recount() {
    var done = lines.filter(function (line) { return line.getAttribute("data-done") === "1"; }).length;
    progressEl.textContent = done + " / " + lines.length + " enregistrées par toi";
    document.querySelectorAll(".take-group").forEach(function (group) {
      var rows = group.querySelectorAll(".take-line");
      var ready = group.querySelectorAll(".take-line.is-done").length;
      var slot = group.querySelector("[data-count]");
      if (slot) slot.textContent = ready + "/" + rows.length;
    });
  }

  function stopTracks() {
    if (processor) {
      processor.disconnect();
      processor.onaudioprocess = null;
      processor = null;
    }
    if (source) {
      source.disconnect();
      source = null;
    }
    if (stream) {
      stream.getTracks().forEach(function (track) { track.stop(); });
      stream = null;
    }
    if (audioCtx) {
      audioCtx.close();
      audioCtx = null;
    }
    if (tick) {
      clearInterval(tick);
      tick = null;
    }
    startBtn.classList.remove("is-live");
    startBtn.disabled = false;
    stopBtn.disabled = true;
  }

  function stop() {
    var parts = chunks.slice();
    var rate = sampleRate;
    stopTracks();
    var samples = mergeChunks(parts);
    if (!samples.length) {
      setStatus("Aucun son capturé. Réessaie.", true);
      return;
    }
    blob = encodeWav(samples, rate);
    blobUrl = URL.createObjectURL(blob);
    showPreview(blobUrl, "À écouter avant de garder");
    saveBtn.disabled = false;
    setStatus("");
  }

  function start() {
    if (!current) {
      setStatus("Choisis une phrase.", true);
      return;
    }
    clearBlob();
    chunks = [];
    setStatus("");
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (media) {
      stream = media;
      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      sampleRate = audioCtx.sampleRate;
      source = audioCtx.createMediaStreamSource(stream);
      processor = audioCtx.createScriptProcessor(4096, 1, 1);
      processor.onaudioprocess = function (event) {
        chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
      };
      var mute = audioCtx.createGain();
      mute.gain.value = 0;
      source.connect(processor);
      processor.connect(mute);
      mute.connect(audioCtx.destination);
      startedAt = Date.now();
      tick = setInterval(function () {
        var elapsed = Date.now() - startedAt;
        setTimer(elapsed);
        if (elapsed >= MAX_MS) stop();
      }, 100);
      startBtn.disabled = true;
      startBtn.classList.add("is-live");
      stopBtn.disabled = false;
      saveBtn.disabled = true;
    }).catch(function () {
      setStatus("Micro indisponible. Autorise le micro pour cette page.", true);
    });
  }

  function save() {
    if (!current || !blob || saving) return;
    saving = true;
    saveBtn.disabled = true;
    setStatus("Enregistrement…");
    var body = new FormData();
    body.append("item_id", current.getAttribute("data-id"));
    body.append("audio", blob, "prise.wav");
    fetch("/admin/voix/enregistrer", { method: "POST", body: body })
      .then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok || !data.ok) throw new Error(data.error || "Échec");
          return data;
        });
      })
      .then(function (data) {
        current.setAttribute("data-done", "1");
        current.setAttribute("data-manual", "1");
        current.setAttribute("data-url", data.url);
        current.classList.add("is-done");
        var mark = current.querySelector(".take-mark");
        if (mark) mark.textContent = "enregistré";
        showPreview(data.url, "Ta prise");
        clearBlob();
        recount();
        setStatus("Gardé.");
        var following = nextMissing(current);
        if (following && following !== current) select(following);
      })
      .catch(function (err) {
        setStatus(err.message || "Échec", true);
        saveBtn.disabled = false;
      })
      .then(function () { saving = false; });
  }

  function applyFilters() {
    var filter = document.querySelector(".take-filters button.is-on");
    var groupId = filter ? filter.getAttribute("data-filter") : "all";
    var query = (searchEl.value || "").trim().toLowerCase();
    document.body.classList.toggle("only-missing", onlyMissing.checked);
    document.querySelectorAll(".take-group").forEach(function (group) {
      var matchGroup = groupId === "all" || group.getAttribute("data-group") === groupId;
      group.classList.toggle("is-hidden", !matchGroup);
    });
    lines.forEach(function (line) {
      var text = (line.getAttribute("data-prompt") || "").toLowerCase();
      line.classList.toggle("is-hidden", query && text.indexOf(query) === -1);
    });
  }

  lines.forEach(function (line) {
    line.addEventListener("click", function () { select(line); });
  });
  startBtn.addEventListener("click", start);
  stopBtn.addEventListener("click", stop);
  saveBtn.addEventListener("click", save);
  nextBtn.addEventListener("click", function () {
    var line = nextMissing(current);
    if (line) select(line);
  });
  document.querySelectorAll(".take-filters button").forEach(function (button) {
    button.addEventListener("click", function () {
      document.querySelectorAll(".take-filters button").forEach(function (item) {
        item.classList.toggle("is-on", item === button);
      });
      applyFilters();
    });
  });
  onlyMissing.addEventListener("change", applyFilters);
  searchEl.addEventListener("input", applyFilters);

  var first = lines.filter(function (line) {
    return line.getAttribute("data-done") !== "1" && line.closest("[data-group='compter']");
  })[0] || lines.filter(function (line) { return line.getAttribute("data-done") !== "1"; })[0] || lines[0];
  select(first);
  document.querySelectorAll(".take-filters button").forEach(function (button) {
    button.classList.toggle("is-on", button.getAttribute("data-filter") === "compter");
  });
  applyFilters();
})();
