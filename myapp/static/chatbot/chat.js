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

  var conversationsUrl = root.dataset.conversationsUrl;
  var guestChatUrl = root.dataset.guestChatUrl;
  var csrf = root.querySelector('input[name="csrfmiddlewaretoken"]');
  var conversationKey = "chatbot:conversation:" + root.dataset.accountId;
  var conversation = null;
  var STORAGE_KEY = "chatbot:guest-history:v2";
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
    if (conversationsUrl) return;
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
    if (conversationsUrl) return null;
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
      reply: "See /showpackage for current package prices." },
    { keys: ["bedroom","bed"],
      reply: "Bedrooms use layered lighting, custom wardrobes, and neutral bases. See /showportfolio for examples." },
    { keys: ["kitchen","modular","cabinet"],
      reply: "Kitchens are built around the work triangle with marine-grade ply and quartz counters. See /showpackage." },
    { keys: ["study","office","desk"],
      reply: "Study rooms get built-in shelving and warm task lighting. See /showportfolio (filter: Study)." },
    { keys: ["booking","book","appointment","consult"],
      reply: "Sign in, choose a package at /showpackage, and select Book Now to see the deposit and available services." },
    { keys: ["payment","pay","invoice"],
      reply: "Visit /payment-history to see your payments after you sign in." },
    { keys: ["portfolio","project","gallery"],
      reply: "Explore our work at /showportfolio/." },
    { keys: ["package","plan","tier"],
      reply: "Browse available packages at /showpackage." },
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
        if ((" " + m.replace(/[^a-z0-9 ]/g, " ") + " ").includes(" " + KB[i].keys[j] + " ")) return KB[i].reply;
      }
    }
    return null;
  }

  function setConversation(id) {
    conversation = id;
    try {
      if (id) sessionStorage.setItem(conversationKey, id);
      else sessionStorage.removeItem(conversationKey);
    } catch (error) {
      // The chat still works when browser storage is unavailable.
    }
  }

  async function chatRequest(url, payload) {
    var options = { headers: { Accept: "application/json" } };
    if (payload) {
      options.method = "POST";
      options.headers["Content-Type"] = "application/json";
      options.headers["X-CSRFToken"] = csrf.value;
      options.body = JSON.stringify(payload);
    }
    var response = await fetch(url, options);
    if (!response.ok) {
      var error = new Error("Chat request failed: " + response.status);
      error.status = response.status;
      throw error;
    }
    return response.json();
  }

  function setBusy(busy) {
    state.busy = busy;
    send.disabled = busy;
    newBtn.disabled = busy;
    if (busy) showTyping();
    else hideTyping();
  }

  async function sendMessage() {
    var msg = input.value.trim();
    if (!msg || state.busy) return;

    var pendingMessage = renderMessage("user", msg);
    input.value = "";
    input.focus();
    setBusy(true);

    try {
      if (!conversationsUrl) {
        var guestReply = await chatRequest(guestChatUrl, { message: msg });
        renderMessage("bot", guestReply.reply);
        return;
      }
      if (!conversation) {
        var created = await chatRequest(conversationsUrl, {});
        setConversation(created.id);
      }
      var response = await chatRequest(conversationsUrl + conversation + "/message/", { message: msg });
      var assistant = response.assistant_message;
      var row = renderMessage("bot", assistant.content, assistant.created_at);
      if (typeof response.result_url === "string" && /^\/ai-room-result\/\d+\/$/.test(response.result_url)) {
        var link = document.createElement("a");
        link.href = response.result_url;
        link.textContent = "View room design";
        row.querySelector(".message-content").append(document.createElement("br"), link);
      }
    } catch (error) {
      if (!conversationsUrl && error.status === 503) {
        var fallback = localReply(msg);
        if (fallback) {
          renderMessage("bot", fallback);
          return;
        }
      }
      pendingMessage.remove();
      if (error.status === 404) setConversation(null);
      var message = "I couldn't get a reply. You can try again in a moment.";
      if (error.status === 401 || error.status === 403) {
        message = "Refresh the page and sign in again if prompted, then resend your message.";
      } else if (error.status === 503) {
        message = "The AI assistant is temporarily unavailable. Please try again shortly.";
      } else if (error.status === 429) {
        message = "Too many messages. Wait a minute and try again.";
      }
      renderMessage("bot", message);
      input.value = msg;
    } finally {
      setBusy(false);
    }
  }

  async function restoreConversation() {
    var id;
    try { id = sessionStorage.getItem(conversationKey); }
    catch (error) { return; }
    if (!id || !/^\d+$/.test(id)) return;
    setBusy(true);
    try {
      var history = await chatRequest(conversationsUrl + id + "/messages/");
      setConversation(id);
      if (!history.length) return;
      messages.replaceChildren();
      history.forEach(function (entry) {
        renderMessage(entry.role === "user" ? "user" : "bot", entry.content, entry.created_at);
      });
    } catch (error) {
      setConversation(null);
    } finally {
      setBusy(false);
    }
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
    setConversation(null);
    messages.replaceChildren();
    var greet = conversationsUrl
      ? "Ask me about room design or send a general question."
      : "Ask about design services or send a general question. Sign in to save your chats.";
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
  if (conversationsUrl) restoreConversation();
  var saved = load();
  if (saved && saved.length) {
    messages.innerHTML = "";
    saved.forEach(function (m) {
      renderMessage(m.role, m.text, Date.now());
    });
  }
})();
