document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", () => { const button = form.querySelector('button[type="submit"]'); if (button) button.setAttribute("aria-busy", "true"); });
  });
  document.querySelectorAll("[data-auto-submit]").forEach((control) => {
    control.addEventListener("change", () => control.form?.requestSubmit());
  });
});
document.addEventListener("click", (event) => {
  const flip = event.target.closest("[data-flip-target]");
  if (flip) { const card = document.getElementById(flip.dataset.flipTarget); if (card) { card.classList.toggle("is-visible"); flip.setAttribute("aria-expanded", card.classList.contains("is-visible") ? "true" : "false"); } }
  const speak = event.target.closest("[data-speak]");
  if (speak && "speechSynthesis" in window) { const utterance = new SpeechSynthesisUtterance(speak.dataset.speak); const map = { zh: "zh-CN", ru: "ru-RU", it: "it-IT", es: "es-ES", ja: "ja-JP" }; utterance.lang = map[speak.dataset.lang] || "en-US"; window.speechSynthesis.cancel(); window.speechSynthesis.speak(utterance); }
});
