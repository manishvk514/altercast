/* Site analytics tracker. One line on a page:
   <script defer src="https://<space>.hf.space/t.js" data-site="demo"></script>
   Who: open the page with ?for=<name>; the name stays with that browser for later visits.
   Custom events: window.pageTracker.track("name", {key: value}). */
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

  var vid = get(L, "pt_vid"); if (!vid) { vid = rid(); put(L, "pt_vid", vid); }
  var q = new URLSearchParams(location.search);
  var who = q.get("for") || q.get("ref_name") || "";
  if (who) put(L, "pt_who", who); else who = get(L, "pt_who") || "";
  // a session ends after 30 minutes without activity
  var sid = get(SS, "pt_sid"), last = +(get(L, "pt_last") || 0);
  if (!sid || Date.now() - last > 30 * 60 * 1000) { sid = rid(); put(SS, "pt_sid", sid); }

  var ctx = {
    url: location.origin + location.pathname, query: location.search.replace(/([?&])for=[^&]*&?/, "$1").replace(/[?&]$/, ""),
    title: document.title, ref: document.referrer, lang: navigator.language,
    tz: (Intl.DateTimeFormat().resolvedOptions() || {}).timeZone || "",
    screen: screen.width + "x" + screen.height, window: innerWidth + "x" + innerHeight,
    dpr: window.devicePixelRatio || 1, touch: "ontouchstart" in window
  };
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
    queue.push({ t: Date.now(), n: String(n), p: p || {}, s: sid }); put(L, "pt_last", String(Date.now())); save(); soon();
  }

  var t0 = Date.now(), visibleMs = 0, visSince = document.visibilityState === "visible" ? t0 : 0;
  track("view", { path: location.pathname, title: document.title, ref: document.referrer });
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
  function label(el) {
    var t = (el.getAttribute("aria-label") || el.innerText || el.value || el.title || el.alt || "").replace(/\s+/g, " ").trim();
    return t.slice(0, 60) || el.tagName.toLowerCase();
  }
  if (AUTO) {
    document.addEventListener("click", function (e) {
      var el = e.target && e.target.closest && e.target.closest("a,button,[role=button],[data-track],summary,label");
      if (!el) return;
      track("click", { el: label(el), id: el.id || "", href: el.href ? String(el.href).slice(0, 200) : "" });
    }, true);
    document.addEventListener("change", function (e) {
      var el = e.target; if (!el || !el.tagName) return;
      if (el.tagName === "SELECT") track("choose", { el: el.getAttribute("aria-label") || el.name || el.id, value: el.options[el.selectedIndex] ? el.options[el.selectedIndex].text : "" });
    }, true);
  }
  window.addEventListener("error", function (e) { track("error", { msg: String(e.message).slice(0, 150), at: (e.filename || "").split("/").pop() + ":" + e.lineno }); });
  window.pageTracker = { track: track, who: function () { return who; } };
  if (queue.length) soon();
})();
