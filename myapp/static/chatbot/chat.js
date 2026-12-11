/* ============================================================
   CHATBOT CONTROLLER — Working send button + full features
   ============================================================ */
(function () {
  "use strict";

  var root = document.getElementById("chatbot-root");
  if (!root || root.dataset.ready === "1") return;
  root.dataset.ready = "1";

  /* ---------- Element refs ---------- */
  var toggle   = document.getElementById("chatbot-toggle");
  var win      = document.getElementById("chatbot-window");
  var closeBtn = document.getElementById("chatbot-close");
  var newBtn   = document.getElementById("chatbot-new-chat");
  var messages = document.getElementById("chatbot-messages");
  var typing   = document.getElementById("chatbot-typing");
  var input    = document.getElementById("chatbot-input");
  var send     = document.getElementById("chatbot-send");

  if (!toggle || !win || !input || !send || !messages) {
    console.error("[chatbot] missing required elements");
    return;
  }

  var STORAGE_KEY = "chatbot:history:v1";
  var MAX_STORED = 40;

  var state = {
    open: false,
    busy: false
  };

  /* ---------- Icon templates ---------- */
  var ICON = {
    bot: '<svg viewBox="0 0 24 24" fill="none"><path d="M12 3l1.8 5.4L19 10l-5.2 1.6L12 17l-1.8-5.4L5 10l5.2-1.6L12 3z" fill="currentColor"/></svg>',
    user: '<svg viewBox="0 0 24 24" fill="none"><circle cx="12" cy="8" r="3.6" stroke="currentColor" stroke-width="1.7"/><path d="M4.5 20c1.2-3.6 4-5.4 7.5-5.4s6.3 1.8 7.5 5.4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>'
  };

  /* ---------- Helpers ---------- */
  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }
  function scrollBottom() {
    messages.scrollTop = messages.scrollHeight;
  }
  function save() {
    try {
      var arr = [];
      messages.querySelectorAll(".chat-message").forEach(function (row) {
        var isUser = row.classList.contains("user-message");
        var content = row.querySelector(".message-content");
        if (content) {
          // strip nested HTML to plain text
          var clone = content.cloneNode(true);
          var time = clone.querySelector(".message-time");
          if (time) time.remove();
          arr.push({
            role: isUser ? "user" : "bot",
            text: clone.innerText.trim()
          });
        }
      });
      localStorage.setItem(STORAGE_KEY, JSON.stringify(arr.slice(-MAX_STORED)));
    } catch (e) {}
  }
  function load() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      var arr = JSON.parse(raw);
      return Array.isArray(arr) ? arr : null;
    } catch (e) { return null; }
  }
  function fmtTime(ts) {
    try {
      return new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    } catch (e) { return ""; }
  }

  /* ---------- Rendering ---------- */
  function renderMessage(role, text, ts) {
    var row = document.createElement("div");
    row.className = "chat-message " + (role === "user" ? "user-message" : "bot-message");

    var av = document.createElement("div");
    av.className = "message-avatar";
    av.innerHTML = role === "user" ? ICON.user : ICON.bot;

    var body = document.createElement("div");
    body.className = "message-content";
    body.innerHTML = esc(text).replace(/\n/g, "<br>");

    var time = document.createElement("span");
    time.className = "message-time";
    time.style.cssText = "display:block;margin-top:.3rem;font-size:.68rem;opacity:.6";
    time.textContent = fmtTime(ts || Date.now());
    body.appendChild(time);

    row.appendChild(av);
    row.appendChild(body);
    messages.appendChild(row);
    scrollBottom();
    save();
    return row;
  }

  /* ---------- Open / close ---------- */
  function setOpen(open) {
    state.open = !!open;
    root.classList.toggle("is-open", state.open);
    toggle.setAttribute("aria-expanded", state.open ? "true" : "false");
    toggle.setAttribute("aria-label", state.open ? "Close AI Interior Assistant" : "Open AI Interior Assistant");
    if (state.open) {
      win.classList.add("active");
      setTimeout(function () { if (state.open) input.focus(); }, 140);
      scrollBottom();
    } else {
      win.classList.remove("active");
      toggle.focus();
    }
  }

  /* ---------- Typing ---------- */
  function showTyping() { typing.hidden = false; scrollBottom(); }
  function hideTyping() { typing.hidden = true; }

  /* ---------- Local knowledge base ---------- */
  var KB = [
    { keys: ["price","pricing","cost","how much","budget"],
      reply: "Our projects typically fall into three bands:\n• Essential — from ₹1.5L\n• Signature — ₹4L–₹9L\n• Atelier — bespoke\n\nSee /showpackage for details." },
    { keys: ["bedroom","bed"],
      reply: "Bedrooms use layered lighting, custom wardrobes, and neutral bases. See /showportfolio for examples." },
    { keys: ["kitchen","modular","cabinet"],
      reply: "Kitchens are built around the work triangle with marine-grade ply and quartz counters. See /showpackage." },
    { keys: ["study","office","desk"],
      reply: "Study rooms get built-in shelving and warm task lighting. See /showportfolio (filter: Study)." },
    { keys: ["booking","book","appointment","consult"],
      reply: "Booking is easy:\n1. Sign in at /Register\n2. Go to /contact and share your space\n3. Our designer replies within a day" },
    { keys: ["payment","pay","invoice"],
      reply: "We accept UPI, bank transfer, and cards. Past invoices: /payment-history" },
    { keys: ["portfolio","project","gallery"],
      reply: "Explore our work at /showportfolio — or filter by room type on /categorywiseportfolio." },
    { keys: ["package","plan","tier"],
      reply: "Three tiers: Essential, Signature, Atelier. See /showpackage." },
    { keys: ["ai","room designer","generate"],
      reply: "Try our AI Room Designer at /ai-room-designer — it generates concept images from your room photo." },
    { keys: ["contact","call","phone","human"],
      reply: "Reach a human designer at /contact — we reply within one working day." },
    { keys: ["hello","hi","hey"],
      reply: "Hello! 👋 Tell me what you're planning — a single room, a full home, or just exploring?" },
    { keys: ["thank","thanks"],
      reply: "You're welcome! 🙌 Whenever you're ready, /contact is the fastest way to reach a designer." }
  ];

  function localReply(message) {
    var m = message.toLowerCase();
    for (var i = 0; i < KB.length; i++) {
      for (var j = 0; j < KB[i].keys.length; j++) {
        if (m.indexOf(KB[i].keys[j]) !== -1) return KB[i].reply;
      }
    }
    return "I'm not sure about that one — but a human designer definitely is.\n\nTry asking about pricing, bedrooms, kitchens, booking, or packages. Or reach out at /contact.";
  }

  /* ---------- Send ---------- */
  function sendMessage() {
    var msg = (input.value || "").trim();
    if (!msg || state.busy) return;

    renderMessage("user", msg);
    input.value = "";
    input.focus();

    state.busy = true;
    send.disabled = true;
    showTyping();

    setTimeout(function () {
      hideTyping();
      var reply = localReply(msg);
      renderMessage("bot", reply);
      state.busy = false;
      send.disabled = false;
    }, 500 + Math.random() * 400);
  }

  /* ---------- Events ---------- */
  toggle.addEventListener("click", function (e) {
    e.preventDefault();
    setOpen(!state.open);
  });

  closeBtn.addEventListener("click", function (e) {
    e.preventDefault();
    setOpen(false);
  });

  newBtn.addEventListener("click", function (e) {
    e.preventDefault();
    messages.innerHTML = "";
    var greet = "Hello 👋\nI'm your AI Interior Assistant.\n\nI can help you design your room. Let's start!";
    renderMessage("bot", greet);
  });

  /* SEND BUTTON — direct click handler (this is the fix) */
  send.addEventListener("click", function (e) {
    e.preventDefault();
    e.stopPropagation();
    sendMessage();
  });

  /* Keyboard: Enter sends the message */
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  /* Close on Escape */
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && state.open) setOpen(false);
  });

  /* ---------- Boot ---------- */
  // Restore history if any
  var saved = load();
  if (saved && saved.length) {
    messages.innerHTML = "";
    saved.forEach(function (m) {
      renderMessage(m.role, m.text, Date.now());
    });
  }
})();
