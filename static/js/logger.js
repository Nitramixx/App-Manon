/* Journal silencieux. Aucune erreur ne doit apparaître à l'écran. */
(function () {
  if (window.ManonLog && window.ManonLog._ready) return;

  var buffer = [];
  var sending = false;
  var flushTimer = null;
  var sid = "local";

  function swallow(fn) {
    try { fn(); } catch (e) {}
  }

  function sessionId() {
    try {
      var existing = sessionStorage.getItem("manon_sid");
      if (existing) return existing;
      var created = (window.crypto && crypto.randomUUID)
        ? crypto.randomUUID()
        : ("s" + Date.now().toString(36) + Math.random().toString(36).slice(2));
      sessionStorage.setItem("manon_sid", created);
      sessionStorage.setItem("manon_session_new", "1");
      return created;
    } catch (e) {
      return "s" + Date.now().toString(36);
    }
  }

  function gameName() {
    try {
      var path = location.pathname || "";
      var match = path.match(/\/games\/([^/]+)/i);
      if (match) return decodeURIComponent(match[1]);
      var marked = document.body && document.body.getAttribute("data-game");
      if (marked) return marked;
      if (path.indexOf("/writing") === 0) return "ecriture";
      return "";
    } catch (e) {
      return "";
    }
  }

  function describe(el) {
    if (!el || el.nodeType !== 1) return "vide";
    var marked = el.closest ? el.closest("[data-log-id]") : null;
    if (marked) return String(marked.getAttribute("data-log-id") || "").slice(0, 80);
    if (el === document.body || el === document.documentElement) {
      return el.tagName.toLowerCase();
    }
    var tag = el.tagName.toLowerCase();
    var id = el.id ? ("#" + el.id) : "";
    var cls = "";
    if (typeof el.className === "string" && el.className.trim()) {
      cls = "." + el.className.trim().split(/\s+/).slice(0, 2).join(".");
    }
    var text = "";
    if (!el.childNodes || el.childNodes.length < 12) {
      text = (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 30);
    }
    var desc = tag + id + cls;
    if (text) desc += " " + text;
    return desc.slice(0, 80);
  }

  function isInteractive(el) {
    if (!el || !el.closest) return false;
    return !!el.closest("a, button, [role='button'], input, canvas, [data-log-id]");
  }

  function base(type) {
    return {
      type: type,
      ts: new Date().toISOString(),
      session_id: sid,
      page: location.pathname,
      game: gameName(),
      viewport: { w: window.innerWidth || 0, h: window.innerHeight || 0 }
    };
  }

  function push(event) {
    buffer.push(event);
    if (buffer.length > 500) buffer = buffer.slice(buffer.length - 500);
    if (buffer.length >= 20) scheduleFlush();
  }

  function scheduleFlush() {
    if (flushTimer) return;
    flushTimer = setTimeout(function () {
      flushTimer = null;
      flush();
    }, 0);
  }

  function restore(batch) {
    buffer = batch.concat(buffer);
    if (buffer.length > 500) buffer = buffer.slice(buffer.length - 500);
  }

  function flush() {
    if (sending || buffer.length === 0) return;
    sending = true;
    var batch = buffer.splice(0, buffer.length);
    fetch("/api/log", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ events: batch }),
      keepalive: true
    }).then(function (res) {
      if (!res.ok) throw new Error("status");
      sending = false;
      if (buffer.length >= 20) flush();
    }).catch(function () {
      restore(batch);
      sending = false;
    });
  }

  function beacon() {
    if (!buffer.length || !navigator.sendBeacon) return;
    var batch = buffer.slice();
    var blob = new Blob([JSON.stringify({ events: batch })], { type: "application/json" });
    var accepted = navigator.sendBeacon("/api/log", blob);
    if (accepted) buffer = [];
  }

  sid = sessionId();

  document.addEventListener("pointerdown", function (ev) {
    swallow(function () {
      var width = window.innerWidth || 1;
      var height = window.innerHeight || 1;
      var event = base("click");
      event.target = describe(ev.target);
      event.x = Math.max(0, Math.min(1, (ev.clientX || 0) / width));
      event.y = Math.max(0, Math.min(1, (ev.clientY || 0) / height));
      event.interactive = isInteractive(ev.target);
      push(event);
    });
  }, true);

  document.addEventListener("visibilitychange", function () {
    swallow(function () {
      push(base(document.hidden ? "visibility_hidden" : "visibility_visible"));
      if (document.hidden) flush();
    });
  });

  window.addEventListener("pagehide", function () {
    swallow(beacon);
  });

  setInterval(function () { swallow(flush); }, 10000);

  swallow(function () {
    var isNew = false;
    try { isNew = sessionStorage.getItem("manon_session_new") === "1"; } catch (e) {}
    if (isNew) {
      try { sessionStorage.removeItem("manon_session_new"); } catch (e) {}
      push(base("session_start"));
    }
    push(base("page_view"));
  });

  window.ManonLog = {
    _ready: true,
    event: function (type, data) {
      swallow(function () {
        var event = base(type || "custom");
        if (data && typeof data === "object") event.data = data;
        push(event);
      });
    }
  };
})();
