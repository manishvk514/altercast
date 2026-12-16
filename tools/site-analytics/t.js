/* Site analytics tracker. One line on a page:
   <script defer src="https://<space>.hf.space/t.js" data-site="demo"></script>
   Who: open the page with ?for=<name>; the name stays with that browser for later visits.
   Custom events: window.pageTracker.track("name", {key: value}).
   Never records what people type (only that a field was used), and never passwords. */
(function () {
  if (window.pageTracker) return;
  var S = document.currentScript;
  var EP = S.src.replace(/\/t\.js.*$/, "") + "/e";
  var SITE = S.getAttribute("data-site") || location.hostname;
  var AUTO = S.getAttribute("data-auto-clicks") !== "false";
  function get(st, k) { try { return st.getItem(k); } catch (e) { return null; } }
  function put(st, k, v) { try { st.setItem(k, v); } catch (e) {} }
  var L = window.localStorage, SS = window.sessionStorage;
  function rid() { return Math.random().toString(36).slice(2, 10) + Date.now().toString(36); }
  function cut(s, n) { return String(s == null ? "" : s).replace(/\s+/g, " ").trim().slice(0, n || 120); }

  var vid = get(L, "pt_vid"), firstVisit = !vid;
  if (!vid) { vid = rid(); put(L, "pt_vid", vid); put(L, "pt_first", String(Date.now())); }
  var visits = +(get(L, "pt_n") || 0);
  var q = new URLSearchParams(location.search);
  var who = q.get("for") || q.get("ref_name") || "";
  if (who) put(L, "pt_who", who); else who = get(L, "pt_who") || "";
  // a session ends after 30 minutes without activity
  var sid = get(SS, "pt_sid"), last = +(get(L, "pt_last") || 0), newSession = false;
  if (!sid || Date.now() - last > 30 * 60 * 1000) { sid = rid(); put(SS, "pt_sid", sid); newSession = true; visits += 1; put(L, "pt_n", String(visits)); }

  function mq(x) { try { return matchMedia(x).matches; } catch (e) { return false; } }
  var nav = navigator, con = nav.connection || {};
  var utm = {};
  ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "ref", "src"].forEach(function (k) { if (q.get(k)) utm[k] = cut(q.get(k), 80); });
  var ctx = {
    url: location.origin + location.pathname, query: location.search.replace(/([?&])for=[^&]*&?/, "$1").replace(/[?&]$/, ""),
    title: document.title, ref: document.referrer, lang: nav.language, langs: (nav.languages || []).slice(0, 5).join(", "),
    tz: (Intl.DateTimeFormat().resolvedOptions() || {}).timeZone || "", tzoff: -new Date().getTimezoneOffset(),
    screen: screen.width + "x" + screen.height, window: innerWidth + "x" + innerHeight, depth: screen.colorDepth,
    dpr: window.devicePixelRatio || 1, touch: "ontouchstart" in window, points: nav.maxTouchPoints || 0,
    cores: nav.hardwareConcurrency || 0, mem: nav.deviceMemory || 0, platform: nav.platform || "",
    net: con.effectiveType || "", down: con.downlink || 0, rtt: con.rtt || 0, saver: !!con.saveData,
    dark: mq("(prefers-color-scheme: dark)"), motion: mq("(prefers-reduced-motion: reduce)"),
    app: mq("(display-mode: standalone)"), cookies: nav.cookieEnabled, dnt: nav.doNotTrack === "1",
    online: nav.onLine, first: firstVisit, visit_no: visits, first_seen: +(get(L, "pt_first") || Date.now()),
    utm: utm
  };
  // exact phone model / OS version where the browser offers it (Chrome, Edge, Android)
  try {
    if (nav.userAgentData && nav.userAgentData.getHighEntropyValues) {
      nav.userAgentData.getHighEntropyValues(["model", "platformVersion", "fullVersionList"]).then(function (h) {
        var b = (h.fullVersionList || []).filter(function (x) { return !/Not.A.Brand|Chromium/i.test(x.brand); })[0];
        track("device", { model: cut(h.model, 60), os: cut((h.platform || "") + " " + (h.platformVersion || ""), 40), browser: b ? cut(b.brand + " " + b.version, 50) : "" });
      }).catch(function () {});
    }
  } catch (e) {}

  var queue = [];
  try { queue = JSON.parse(get(L, "pt_q") || "[]").slice(-300); } catch (e) {}
  put(L, "pt_q", "[]");
  var sending = false, timer = null;

  function save() { put(L, "pt_q", JSON.stringify(queue.slice(-300))); }
  function body(batch) { return JSON.stringify({ site: SITE, vid: vid, sid: sid, who: who, ctx: ctx, ev: batch }); }
  function send() {
    timer = null;
    if (sending || !queue.length) return;
    var batch = queue.splice(0, 100); sending = true; save();
    fetch(EP, { method: "POST", body: body(batch), keepalive: true, headers: { "Content-Type": "text/plain" } })
      .then(function (r) { if (!r.ok && r.status !== 400 && r.status !== 413) throw 0; })
      .catch(function () { queue = batch.concat(queue); save(); setTimeout(send, 20000); }) // Space asleep: try again
      .then(function () { sending = false; if (queue.length) soon(); });
  }
  function soon() { if (!timer) timer = setTimeout(send, 2000); }
  function flush() { // page is going away: beacon what is left
    if (!queue.length) return;
    var batch = queue.splice(0, 100);
    var ok = false;
    try { ok = navigator.sendBeacon(EP, new Blob([body(batch)], { type: "text/plain" })); } catch (e) {}
    if (!ok) queue = batch.concat(queue);
    save();
  }
  function track(n, p) {
    var path = location.pathname + location.hash;
    var pp = p || {}; if (!("path" in pp)) pp.path = path;
    queue.push({ t: Date.now(), n: String(n), p: pp, s: sid }); put(L, "pt_last", String(Date.now())); save(); soon();
  }

  var t0 = Date.now(), visibleMs = 0, visSince = document.visibilityState === "visible" ? t0 : 0;
  track("view", { path: location.pathname, title: document.title, ref: document.referrer, new_session: newSession });
  window.addEventListener("load", function () {
    setTimeout(function () {
      try {
        var n = performance.getEntriesByType("navigation")[0];
        if (n) track("speed", { load_ms: Math.round(n.loadEventEnd || n.duration), ttfb_ms: Math.round(n.responseStart) });
      } catch (e) {}
    }, 0);
  });
  setInterval(function () { if (document.visibilityState === "visible") track("hb", { vis: true }); }, 15000);
  document.addEventListener("visibilitychange", function () {
    var vis = document.visibilityState === "visible";
    if (vis) visSince = Date.now(); else if (visSince) { visibleMs += Date.now() - visSince; visSince = 0; }
    track(vis ? "back" : "away", {});
    if (!vis) flush();
  });
  window.addEventListener("pagehide", function () {
    if (visSince) { visibleMs += Date.now() - visSince; visSince = 0; }
    track("leave", { open_s: Math.round((Date.now() - t0) / 1000), seen_s: Math.round(visibleMs / 1000) });
    flush();
  });
  var marks = {};
  window.addEventListener("scroll", function () {
    var h = document.documentElement.scrollHeight - innerHeight; if (h <= 0) return;
    var pct = Math.round(100 * scrollY / h);
    [25, 50, 75, 100].forEach(function (m) { if (pct >= m - 2 && !marks[m]) { marks[m] = 1; track("scroll", { pct: m }); } });
  }, { passive: true });

  // single-page apps: every screen change is its own "page" event
  var lastPath = location.pathname + location.hash;
  function routed() {
    var p = location.pathname + location.hash;
    if (p === lastPath) return;
    lastPath = p; marks = {};
    setTimeout(function () { track("page", { path: p, title: document.title }); }, 50);
  }
  ["pushState", "replaceState"].forEach(function (m) {
    var orig = history[m];
    history[m] = function () { var r = orig.apply(this, arguments); routed(); return r; };
  });
  window.addEventListener("popstate", routed);
  window.addEventListener("hashchange", routed);

  function label(el) {
    var t = el.getAttribute("data-track") || el.getAttribute("aria-label") || el.innerText || el.value || el.title || el.alt || "";
    return cut(t, 60) || el.tagName.toLowerCase();
  }
  function fieldName(el) {
    var lab = el.id && document.querySelector('label[for="' + el.id + '"]');
    return cut(el.getAttribute("aria-label") || (lab && lab.innerText) || el.placeholder || el.name || el.id || el.type, 50);
  }
  if (AUTO) {
    document.addEventListener("click", function (e) {
      var el = e.target && e.target.closest && e.target.closest("a,button,[role=button],[role=tab],[data-track],summary,label");
      if (!el) return;
      track("click", { el: label(el), id: el.id || "", href: el.href ? String(el.href).slice(0, 200) : "" });
    }, true);
    var typed = {};
    document.addEventListener("change", function (e) {
      var el = e.target; if (!el || !el.tagName) return;
      if (el.tagName === "SELECT") track("choose", { el: fieldName(el), value: el.options[el.selectedIndex] ? cut(el.options[el.selectedIndex].text, 60) : "" });
      else if (el.type === "file") {
        var fs = Array.prototype.slice.call(el.files || [], 0, 5);
        track("file", { el: fieldName(el), count: (el.files || []).length, names: fs.map(function (f) { return cut(f.name, 60); }).join(", "), mb: Math.round(fs.reduce(function (a, f) { return a + f.size; }, 0) / 1e5) / 10, types: fs.map(function (f) { return f.type; }).join(", ") });
      } else if (el.type === "checkbox" || el.type === "radio") track("toggle", { el: fieldName(el), on: !!el.checked, value: cut(el.value, 40) });
      else if (el.type === "range") track("slider", { el: fieldName(el), value: el.value });
    }, true);
    document.addEventListener("input", function (e) { // that a field was used, never what was typed
      var el = e.target; if (!el || !/^(INPUT|TEXTAREA)$/.test(el.tagName) || /^(range|checkbox|radio|file)$/.test(el.type)) return;
      var k = fieldName(el); if (typed[k]) return; typed[k] = 1;
      track("typed", { el: k, secret: el.type === "password" });
    }, true);
    document.addEventListener("submit", function (e) { var f = e.target; track("submit", { el: cut(f.getAttribute("aria-label") || f.id || f.name || "form", 50) }); }, true);
    document.addEventListener("drop", function (e) {
      var fs = e.dataTransfer && e.dataTransfer.files; if (!fs || !fs.length) return;
      track("file", { el: "dropped", count: fs.length, names: Array.prototype.slice.call(fs, 0, 5).map(function (f) { return cut(f.name, 60); }).join(", "), mb: Math.round(Array.prototype.reduce.call(fs, function (a, f) { return a + f.size; }, 0) / 1e5) / 10 });
    }, true);
    document.addEventListener("copy", function () { track("copy", { chars: String(getSelection() || "").length }); });
    document.addEventListener("fullscreenchange", function () { track("fullscreen", { on: !!document.fullscreenElement }); });
    // any video or audio on the page: play / pause / end, with position
    var mediaName = function (m) { return cut(m.getAttribute("data-track") || m.title || (m.currentSrc || "").split("/").pop().split("?")[0] || m.tagName.toLowerCase(), 60); };
    ["play", "pause", "ended", "seeked"].forEach(function (ev) {
      document.addEventListener(ev, function (e) {
        var m = e.target; if (!m || !/^(VIDEO|AUDIO)$/.test(m.tagName) || m.dataset.ptSkip) return;
        if (m.tagName === "AUDIO" && !m.controls) return; // background sound effects
        track("media_" + ev, { media: mediaName(m), at: Math.round(m.currentTime * 10) / 10, of: Math.round(m.duration || 0) });
      }, true);
    });
  }
  window.addEventListener("error", function (e) { track("error", { msg: cut(e.message, 150), at: (e.filename || "").split("/").pop() + ":" + e.lineno }); });
  window.addEventListener("unhandledrejection", function (e) { track("error", { msg: cut((e.reason && (e.reason.message || e.reason)) || "promise rejected", 150), at: "promise" }); });
  window.addEventListener("online", function () { track("online", {}); });
  window.addEventListener("offline", function () { track("offline", {}); });
  window.pageTracker = { track: track, who: function () { return who; }, visitor: vid };
  if (queue.length) soon();
})();
