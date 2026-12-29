// "Your Claude API key" panel. The key stays in this browser: sessionStorage by default,
// localStorage only when "Remember on this device" is ticked. It is never put in a URL,
// never logged and never shown again after it is saved. upload.js reads it with
// RunSenseKey.get() and sends it only in the X-Anthropic-Key header of an analysis request.
(function () {
  "use strict";
  var NAME = "runsense.claudeKey";

  function store(kind) {
    try { return window[kind]; } catch (e) { return null; }
  }
  function read(kind) {
    var s = store(kind);
    try { return s ? s.getItem(NAME) : null; } catch (e) { return null; }
  }
  function write(kind, value) {
    var s = store(kind);
    try {
      if (!s) return false;
      if (value === null) s.removeItem(NAME); else s.setItem(NAME, value);
      return true;
    } catch (e) { return false; }
  }

  var RunSenseKey = {
    get: function () { return read("sessionStorage") || read("localStorage") || ""; },
    remembered: function () { return !!read("localStorage"); },
    save: function (key, remember) {
      write(remember ? "sessionStorage" : "localStorage", null);
      return write(remember ? "localStorage" : "sessionStorage", key);
    },
    forget: function () {
      write("sessionStorage", null);
      write("localStorage", null);
    },
    // Problems that stop a save; a key that does not start with sk-ant- only gets a warning.
    problem: function (key) {
      if (!key) return "Paste your Claude API key, then choose Save key.";
      if (/\s/.test(key)) return "The key has a space or line break in it. Copy it again from the Claude Console.";
      if (key.length < 20) return "That key is too short. Copy the whole key from the Claude Console.";
      return "";
    }
  };
  window.RunSenseKey = RunSenseKey;

  function $(id) { return document.getElementById(id); }

  function render(message) {
    var on = !!RunSenseKey.get();
    $("key-state").setAttribute("data-on", on ? "true" : "false");
    $("key-state-text").textContent = on ? "Using your key" : "Template mode";
    $("key-mode").textContent = message || (on
      ? "Using your key: each report gets a short summary written by Claude."
      : "Template mode: add your Claude key for AI-written results. Without one you still get the full rule-based report.");
    $("forget").hidden = !on;
    $("remember").checked = RunSenseKey.remembered();
  }

  function showError(text) {
    var err = $("key-err"), input = $("apikey");
    err.textContent = text;
    err.hidden = !text;
    if (text) input.setAttribute("aria-invalid", "true"); else input.removeAttribute("aria-invalid");
  }

  function init() {
    var panel = $("byok");
    if (!panel) return;
    panel.hidden = false;
    var input = $("apikey");
    input.value = "";  // never prefilled
    render();

    $("keyform").addEventListener("submit", function (e) {
      e.preventDefault();
      var key = input.value.trim();
      var problem = RunSenseKey.problem(key);
      if (problem) { showError(problem); input.focus(); return; }
      showError("");
      var remember = $("remember").checked;
      if (!RunSenseKey.save(key, remember)) {
        showError("This browser blocks storage for this page, so the key could not be saved. Allow site data and try again.");
        return;
      }
      input.value = "";
      var where = remember ? "on this device" : "until you close this tab";
      render(key.indexOf("sk-ant-") === 0
        ? "Key saved " + where + ". Using your key: each report gets a short summary written by Claude."
        : "Key saved " + where + ". Claude API keys usually start with sk-ant-; if AI results fail, check the key.");
    });
    // clear the error once the visitor starts fixing it
    input.addEventListener("input", function () { if (!$("key-err").hidden) showError(""); });
    $("forget").addEventListener("click", function () {
      RunSenseKey.forget();
      render("Key removed from this browser. Template mode: add your Claude key for AI-written results.");
      input.focus();
    });
    // ticking or unticking moves a saved key between the two stores
    $("remember").addEventListener("change", function () {
      var key = RunSenseKey.get();
      if (key) {
        RunSenseKey.save(key, $("remember").checked);
        render($("remember").checked ? "Your key is now remembered on this device."
                                     : "Your key is now kept only until you close this tab.");
      }
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
