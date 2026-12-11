document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("#unit-quiz");
  const progress = document.querySelector("[data-quiz-progress]");
  if (!form) return;
  const update = () => {
    const inputs = [...form.querySelectorAll('input[type="radio"]')];
    const groups = [...new Set(inputs.map((input) => input.name))];
    const answered = groups.filter((name) => inputs.some((input) => input.name === name && input.checked)).length;
    if (progress) progress.textContent = answered + " / " + groups.length + " answered · 80% to pass";
  };
  form.addEventListener("change", update);
  form.addEventListener("submit", () => { const button = form.querySelector('button[type="submit"]'); if (button) { button.disabled = true; button.textContent = "Checking…"; } });
  update();
});
