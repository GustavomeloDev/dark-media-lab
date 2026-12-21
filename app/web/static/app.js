// Pequenos utilitários de interface (sem dependências externas).
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-copy]");
  if (btn) {
    const el = document.querySelector(btn.dataset.copy);
    if (el) {
      navigator.clipboard.writeText(el.value || el.textContent).then(() => {
        const old = btn.textContent; btn.textContent = "Copiado ✓"; setTimeout(() => (btn.textContent = old), 1500);
      });
    }
  }
  if (ev.target.closest("[data-history-back]")) history.back();
  const conf = ev.target.closest("[data-confirm]");
  if (conf && !confirm(conf.dataset.confirm)) ev.preventDefault();
});

// Pré-visualização do SCORE de oportunidade enquanto os controles são ajustados.
function updateScore() {
  const box = document.getElementById("score-preview");
  if (!box) return;
  let total = 0;
  document.querySelectorAll("input[data-score]").forEach((i) => {
    const out = document.getElementById("v-" + i.name);
    if (out) out.textContent = i.value + "/" + i.max;
    total += Number(i.value || 0);
  });
  box.textContent = total;
}
document.addEventListener("input", (ev) => { if (ev.target.matches("input[data-score]")) updateScore(); });
document.addEventListener("DOMContentLoaded", updateScore);
