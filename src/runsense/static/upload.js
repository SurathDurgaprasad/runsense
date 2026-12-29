// Upload with JavaScript: posts the files to <apiBase>/api/analyze, adds the visitor's key in
// the X-Anthropic-Key header when one is saved, and shows the report in a sandboxed frame.
// Without JavaScript the form still posts to / on the RunSense server (template mode).
(function () {
  "use strict";
  function $(id) { return document.getElementById(id); }

  function endpoint() {
    var cfg = window.RUNSENSE_CONFIG || {};
    var base = String(cfg.apiBase || "").trim().replace(/\/+$/, "");
    if (base) return base + "/api/analyze";
    // a static copy (GitHub Pages) with no server configured cannot analyse anything
    return document.body.getAttribute("data-mode") === "static" ? "" : "api/analyze";
  }

  function message(kind, text, items) {
    var box = $("msg");
    box.textContent = "";
    var p = document.createElement("p");
    p.className = kind;
    p.textContent = text;
    box.appendChild(p);
    if (items && items.length) {
      var ul = document.createElement("ul");
      ul.className = "err";
      items.forEach(function (t) { var li = document.createElement("li"); li.textContent = t; ul.appendChild(li); });
      box.appendChild(ul);
    }
  }

  var blobUrl = "";

  function showReport(html, mode, note) {
    if (blobUrl) URL.revokeObjectURL(blobUrl);
    blobUrl = URL.createObjectURL(new Blob([html], {type: "text/html"}));
    $("dl").href = blobUrl;
    $("newtab").href = blobUrl;
    $("frame").srcdoc = html;
    $("result-mode").textContent = mode === "ai"
      ? "Summary written by Claude with your key. Causes, owners and next steps come from the built-in rules."
      : (note ? note + " " : "") + "Template mode: add your Claude key for AI-written results.";
    $("msg").textContent = "";
    $("intro").hidden = true;
    $("byok").hidden = true;
    $("upload").hidden = true;
    $("result").hidden = false;
    $("main").classList.add("wide");
    $("result-h").focus();
  }

  function reset() {
    $("result").hidden = true;
    $("intro").hidden = false;
    $("byok").hidden = false;
    $("upload").hidden = false;
    $("main").classList.remove("wide");
    $("frame").srcdoc = "";
    $("f").focus();
  }

  function init() {
    var form = $("upload"), go = $("go");
    if (!form || !window.fetch || !window.FormData) return;
    var url = endpoint();
    if (!url) $("offline").hidden = false;
    $("again").addEventListener("click", reset);

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (!url) {
        message("info", "This page has no analysis server connected yet, so it cannot read your files here. " +
                        "Run RunSense on your own machine instead (see Run it yourself), or read the sample report.");
        return;
      }
      var headers = {};
      var key = window.RunSenseKey ? window.RunSenseKey.get() : "";
      if (key) headers["X-Anthropic-Key"] = key;
      var label = go.textContent;
      go.disabled = true;
      go.textContent = key ? "Grouping the failures and asking Claude…" : "Grouping the failures…";
      message("small", "Reading your files…");
      fetch(url, {method: "POST", body: new FormData(form), headers: headers,
                  credentials: "omit", referrerPolicy: "no-referrer"})
        .then(function (resp) {
          var type = resp.headers.get("Content-Type") || "";
          if (resp.ok && type.indexOf("text/html") === 0) {
            return resp.text().then(function (html) {
              showReport(html, resp.headers.get("X-RunSense-Mode"), resp.headers.get("X-RunSense-Note"));
            });
          }
          return resp.json().catch(function () { return {}; }).then(function (data) {
            message("err", data.error || ("The server answered " + resp.status + ". Try again."), data.files);
          });
        })
        .catch(function () {
          message("err", "The analysis server could not be reached. Check your connection and try again; your files are still selected.");
        })
        .then(function () { go.disabled = false; go.textContent = label; });
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
