/* Avero FAQ chat widget - self-contained, no framework.
   Renders all text via textContent (never innerHTML). */
(function () {
  "use strict";

  var root = document.querySelector("[data-avero-chat]");
  if (!root) return;

  var sessionId = null;
  var sending = false;

  // Build UI (DOM only, no innerHTML).
  root.className = "avero-chat";

  var header = document.createElement("div");
  header.className = "avero-chat-header";

  var title = document.createElement("h2");
  title.className = "avero-chat-title";
  title.textContent = "Ask Avero";

  var subtitle = document.createElement("p");
  subtitle.className = "avero-chat-subtitle";
  subtitle.textContent = "Questions about our products and policies.";

  header.appendChild(title);
  header.appendChild(subtitle);

  var notice = document.createElement("div");
  notice.className = "avero-chat-notice";
  notice.textContent = "Automated assistant. Please do not share sensitive personal details (such as passwords or card numbers).";

  var messages = document.createElement("div");
  messages.className = "avero-chat-messages";
  messages.setAttribute("role", "log");
  messages.setAttribute("aria-live", "polite");
  messages.setAttribute("aria-label", "Chat messages");

  var form = document.createElement("form");
  form.className = "avero-chat-form";
  form.setAttribute("autocomplete", "off");

  var input = document.createElement("input");
  input.className = "avero-chat-input";
  input.type = "text";
  input.name = "message";
  input.maxLength = 500;
  input.placeholder = "Type your question...";
  input.setAttribute("aria-label", "Your question");
  input.required = true;

  var sendBtn = document.createElement("button");
  sendBtn.className = "avero-chat-send";
  sendBtn.type = "submit";
  sendBtn.textContent = "Send";

  form.appendChild(input);
  form.appendChild(sendBtn);

  root.appendChild(header);
  root.appendChild(notice);
  root.appendChild(messages);
  root.appendChild(form);

  function addMessage(text, kind) {
    var el = document.createElement("div");
    el.className = "avero-msg avero-msg-" + kind;
    el.textContent = text;
    messages.appendChild(el);
    messages.scrollTop = messages.scrollHeight;
    return el;
  }

  function setSending(isSending) {
    sending = isSending;
    input.disabled = isSending;
    sendBtn.disabled = isSending;
    sendBtn.textContent = isSending ? "Sending..." : "Send";
  }

  // Initial greeting (local, no network).
  addMessage("Hello. I can help with questions about our products, delivery, returns, and contact details.", "assistant");

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (sending) return;

    var text = input.value.trim();
    if (!text) return;

    addMessage(text, "user");
    input.value = "";
    setSending(true);

    var statusEl = addMessage("Thinking...", "status");

    var payload = { message: text };
    if (sessionId) payload.session_id = sessionId;

    fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    })
      .then(function (response) {
        return response.json().catch(function () {
          return { _httpError: true, status: response.status };
        }).then(function (data) {
          data._status = response.status;
          data._ok = response.ok;
          return data;
        });
      })
      .then(function (data) {
        if (statusEl && statusEl.parentNode) {
          statusEl.parentNode.removeChild(statusEl);
        }

        if (!data._ok) {
          var errMsg = "Sorry, something went wrong. Please try again.";
          if (data._status === 429) {
            errMsg = "Too many requests right now. Please wait a moment and try again.";
          }
          addMessage(errMsg, "error");
          return;
        }

        if (data.session_id) {
          sessionId = String(data.session_id);
        }
        var reply = (data && typeof data.reply === "string" && data.reply)
          ? data.reply
          : "Sorry, I couldn't read the response. Please try again.";
        addMessage(reply, "assistant");
      })
      .catch(function () {
        if (statusEl && statusEl.parentNode) {
          statusEl.parentNode.removeChild(statusEl);
        }
        addMessage("Sorry, I couldn't connect. Please check your connection and try again.", "error");
      })
      .finally(function () {
        setSending(false);
        input.focus();
      });
  });
})();
