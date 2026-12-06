(function () {
  var startBtn = document.getElementById("rec-start");
  var stopBtn = document.getElementById("rec-stop");
  var retryBtn = document.getElementById("rec-retry");
  var timerEl = document.getElementById("rec-timer");
  var preview = document.getElementById("rec-preview");
  var b64Input = document.getElementById("sample_recorded_b64");
  var recordedInput = document.getElementById("sample_recorded");
  var readyBadge = document.getElementById("rec-ready");
  var form = document.getElementById("voice-form");
  var submitBtn = document.getElementById("voice-submit");
  var statusEl = document.getElementById("form-status");
  var fileInput = document.getElementById("sample_file");
  if (!startBtn || !b64Input || !form) return;

  var audioCtx = null;
  var stream = null;
  var processor = null;
  var source = null;
  var chunks = [];
  var startedAt = 0;
  var tick = null;
  var sampleRate = 44100;
  var submitting = false;
  var recordedBlob = null;

  function setTimer(ms) {
    timerEl.textContent = (ms / 1000).toFixed(1) + " s";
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
      var s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([view], { type: "audio/wav" });
  }

  function mergeChunks(list) {
    var length = 0;
    list.forEach(function (part) { length += part.length; });
    var merged = new Float32Array(length);
    var offset = 0;
    list.forEach(function (part) {
      merged.set(part, offset);
      offset += part.length;
    });
    return merged;
  }

  function clearRecordingPayload() {
    recordedBlob = null;
    b64Input.value = "";
    if (recordedInput) recordedInput.value = "";
  }

  // Le WAV part comme fichier. Un champ texte est plafonné à 500 Ko,
  // alors que 30 s de voix en font plusieurs Mo (encore plus en base64).
  function attachFile(blob) {
    if (!recordedInput || typeof DataTransfer === "undefined" || typeof File === "undefined") {
      return false;
    }
    try {
      var transfer = new DataTransfer();
      transfer.items.add(new File([blob], "record.wav", { type: "audio/wav" }));
      recordedInput.files = transfer.files;
      return recordedInput.files.length === 1;
    } catch (err) {
      return false;
    }
  }

  function blobToBase64(blob) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () {
        var result = String(reader.result || "");
        var comma = result.indexOf(",");
        resolve(comma >= 0 ? result.slice(comma + 1) : result);
      };
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  }

  async function start() {
    chunks = [];
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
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
    tick = setInterval(function () { setTimer(Date.now() - startedAt); }, 100);
    startBtn.disabled = true;
    stopBtn.disabled = false;
    retryBtn.disabled = true;
    preview.hidden = true;
    readyBadge.hidden = true;
    clearRecordingPayload();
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
  }

  function stop() {
    stopTracks();
    var samples = mergeChunks(chunks);
    if (!samples.length) {
      alert("Aucun son capturé. Réessaie l'enregistrement.");
      startBtn.disabled = false;
      stopBtn.disabled = true;
      return;
    }
    var blob = encodeWav(samples, sampleRate);
    recordedBlob = blob;
    preview.src = URL.createObjectURL(blob);
    function markReady() {
      preview.hidden = false;
      readyBadge.hidden = false;
      startBtn.disabled = false;
      stopBtn.disabled = true;
      retryBtn.disabled = false;
    }
    if (attachFile(blob)) {
      b64Input.value = "";
      markReady();
      return;
    }
    blobToBase64(blob).then(function (b64) {
      b64Input.value = b64;
      markReady();
    }).catch(function (err) {
      alert("Impossible de préparer l'audio : " + err);
      startBtn.disabled = false;
      stopBtn.disabled = true;
    });
  }

  function retry() {
    stopTracks();
    chunks = [];
    clearRecordingPayload();
    preview.removeAttribute("src");
    preview.hidden = true;
    readyBadge.hidden = true;
    setTimer(0);
    startBtn.disabled = false;
    stopBtn.disabled = true;
    retryBtn.disabled = true;
  }

  startBtn.addEventListener("click", function () {
    start().catch(function (err) {
      alert("Micro indisponible : " + err);
    });
  });
  stopBtn.addEventListener("click", stop);
  retryBtn.addEventListener("click", retry);

  form.addEventListener("submit", function (ev) {
    if (submitting) {
      ev.preventDefault();
      return;
    }
    if (recordedBlob && attachFile(recordedBlob)) {
      b64Input.value = "";
    }
    var hasUpload = fileInput && fileInput.files && fileInput.files.length > 0;
    var hasFileRecord = recordedInput && recordedInput.files && recordedInput.files.length > 0;
    var hasRecord = hasFileRecord || !!(b64Input.value && b64Input.value.length > 100);
    if (!hasUpload && !hasRecord) {
      ev.preventDefault();
      alert("Enregistre ta voix (Start → Stop) ou choisis un fichier WAV/MP3.");
      return;
    }
    submitting = true;
    if (statusEl) statusEl.hidden = false;
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Création en cours…";
    }
  });
})();
