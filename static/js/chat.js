document.addEventListener("DOMContentLoaded", () => {
  const root = document.querySelector("[data-ai-chat]");
  if (!root) return;

  const transcript = root.querySelector("[data-chat-transcript]");
  const status = root.querySelector("[data-chat-status]");
  const turns = root.querySelector("[data-turn-count]");
  const messageForm = root.querySelector("[data-message-form]");
  const completeForm = root.querySelector("[data-complete-form]");
  const completeButton = completeForm?.querySelector('button[type="submit"]');
  const csrf = root.querySelector('input[name="csrf_token"]')?.value || completeForm?.querySelector('input[name="csrf_token"]')?.value || "";
  const labels = {
    you: root.dataset.you || "You", partner: root.dataset.partner || "AI partner",
    correction: root.dataset.correction || "Suggested correction", example: root.dataset.example || "Example sentence:",
  };

  function addText(parent, tag, className, value) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = value || "";
    parent.append(element);
    return element;
  }

  function renderMessage(message) {
    transcript.querySelector(".chat-empty")?.remove();
    const article = document.createElement("article");
    article.className = `chat-message chat-${message.role}`;
    addText(article, "p", "chat-speaker", message.role === "user" ? labels.you : labels.partner);
    addText(article, "p", "chat-message-text", message.role === "user" ? message.content : message.reply);
    if (message.role === "assistant" && message.feedback) addText(article, "p", "chat-feedback", message.feedback);
    if (message.role === "assistant" && message.correction) {
      const correction = document.createElement("div");
      correction.className = "chat-correction";
      addText(correction, "strong", "", labels.correction);
      addText(correction, "p", "", `${message.correction.original} → ${message.correction.corrected}`);
      addText(correction, "small", "", message.correction.explanation);
      article.append(correction);
    }
    if (message.role === "assistant" && message.example_sentence) {
      const example = document.createElement("p");
      example.className = "chat-example";
      addText(example, "strong", "", `${labels.example}: `);
      addText(example, "span", "", message.example_sentence);
      article.append(example);
    }
    transcript.append(article);
    article.scrollIntoView({ block: "nearest", behavior: "smooth" });
    return article;
  }

  async function postJson(url, data) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify(data || {}),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || root.dataset.requestError || "Request failed. Please try again.");
    return payload;
  }

  messageForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const textarea = messageForm.elements.message;
    const message = textarea.value.trim();
    if (!message) return;
    const button = messageForm.querySelector('button[type="submit"]');
    button.disabled = true;
    status.textContent = "";
    let optimisticMessage = null;
    try {
      optimisticMessage = renderMessage({ role: "user", content: message });
      textarea.value = "";
      const result = await postJson(root.dataset.messageUrl, { message });
      renderMessage(result.message);
      if (turns) turns.textContent = String(result.user_turns);
      if (completeButton) completeButton.disabled = result.user_turns < 3;
      if (result.offline) status.textContent = root.dataset.offlineMessage || "Offline response used";
    } catch (error) {
      status.textContent = error.message;
      // The backend persists successful turns; a failed request leaves the typed message available to retry.
      optimisticMessage?.remove();
      textarea.value = message;
    } finally {
      button.disabled = false;
      textarea.focus();
    }
  });

  completeForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!window.confirm(root.dataset.confirmFinish || "Finish this conversation and claim its one-time 15 XP reward?")) return;
    completeButton.disabled = true;
    status.textContent = "";
    try {
      const result = await postJson(root.dataset.completeUrl, {});
      status.textContent = result.message;
      messageForm?.remove();
      completeForm.remove();
      const completeNotice = document.createElement("p");
      completeNotice.className = "chat-completed";
      completeNotice.textContent = result.message;
      root.querySelector(".chat-finish-row")?.replaceWith(completeNotice);
    } catch (error) {
      status.textContent = error.message;
      completeButton.disabled = false;
    }
  });
});
