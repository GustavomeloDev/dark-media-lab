// Pequenos utilitários de interface (sem dependências externas).
function copyText(btn) {
  const el = document.querySelector(btn.dataset.copy);
  if (!el) return;
  btn.dataset.label = btn.dataset.label || btn.textContent;
  const show = (text, ms) => {
    btn.textContent = text;
    clearTimeout(btn.resetTimer);
    btn.resetTimer = setTimeout(() => (btn.textContent = btn.dataset.label), ms);
  };
  // Se falhar, a área de transferência continua com o texto ANTERIOR: precisa avisar.
  const failed = () => { if (el.select) { el.focus(); el.select(); } show("Não copiou: use Ctrl+C", 6000); };
  try {
    navigator.clipboard.writeText(el.value || el.textContent).then(() => show("Copiado ✓", 1500), failed);
  } catch { failed(); }
}

// Preenche só campos vazios com os dados do roteiro escolhido na lista. Não salva nada.
function fillFromScript(btn) {
  const select = document.querySelector(btn.dataset.fill), status = document.getElementById("fill-status");
  const option = select && select.selectedOptions[0];
  if (!option || !option.value) { status.textContent = "Escolha um roteiro na lista antes de preencher."; return; }
  const filled = [];
  btn.form.querySelectorAll("[data-fill-with]").forEach((field) => {
    const value = (option.dataset[field.dataset.fillWith] || "").trim();
    if (field.value.trim() || !value) return;
    field.value = value;
    filled.push(field.dataset.fillWith === "title" ? "título" : "legenda");
  });
  status.textContent = filled.length
    ? `Preenchido: ${filled.join(" e ")}. Ainda não foi salvo: revise, adapte e clique em Salvar.`
    : "Nada foi preenchido: os campos já têm texto ou o roteiro não tem esses dados.";
}

document.addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-copy]");
  if (btn) copyText(btn);
  const fill = ev.target.closest("[data-fill]");
  if (fill) fillFromScript(fill);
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
