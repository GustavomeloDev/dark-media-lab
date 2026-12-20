"""SCORE DE OPORTUNIDADE (0-100) e categorização.

É um critério EDITORIAL interno, não uma previsão do algoritmo.
Regra inegociável: sem evidência verificável, "interesse atual" vale 0 e a pauta
não pode ser classificada como EXPLOSIVO ou ALTO_POTENCIAL.
"""
from dataclasses import dataclass

CRITERIA: dict[str, tuple[str, int]] = {
    "s_interest": ("Interesse atual", 25),
    "s_retention": ("Potencial de retenção", 25),
    "s_share": ("Potencial de compartilhamento", 20),
    "s_originality": ("Originalidade do ângulo", 15),
    "s_search": ("Potencial de busca", 10),
    "s_ease": ("Facilidade de produção", 5),
}


def clamp_scores(values: dict[str, int], has_evidence: bool) -> dict[str, int]:
    out = {}
    for key, (_, mx) in CRITERIA.items():
        v = int(values.get(key) or 0)
        out[key] = max(0, min(mx, v))
    if not has_evidence:
        out["s_interest"] = 0
    return out


def total(scores: dict[str, int]) -> int:
    return sum(scores[k] for k in CRITERIA)


def categorize(score: int, has_evidence: bool, urgency: str, evergreen: bool, saturated: bool) -> str:
    if saturated:
        return "SATURADO"
    if has_evidence and score >= 80 and urgency == "alta":
        return "EXPLOSIVO"
    if has_evidence and score >= 65:
        return "ALTO_POTENCIAL"
    if evergreen:
        return "EVERGREEN"
    return "EXPERIMENTAL"


@dataclass
class InterestSuggestion:
    value: int
    reason: str


def _parse_traffic(raw: str) -> int:
    s = (raw or "").replace("+", "").replace(".", "").replace(",", "").strip().upper()
    mult = 1
    if s.endswith("K"):
        mult, s = 1_000, s[:-1]
    elif s.endswith("M"):
        mult, s = 1_000_000, s[:-1]
    try:
        return int(float(s) * mult)
    except ValueError:
        return 0


def suggest_interest(evidence: list[tuple[str, dict]]) -> InterestSuggestion:
    """Sugere a nota de 'interesse atual' a partir das métricas reais das evidências.

    Apenas uma sugestão transparente; a decisão final é humana.
    """
    if not evidence:
        return InterestSuggestion(0, "Sem evidência verificável: interesse atual = 0.")
    best, reasons = 0, []
    for source, m in evidence:
        if source == "google_trends":
            t = _parse_traffic(str(m.get("approx_traffic", "")))
            v = 25 if t >= 100_000 else 21 if t >= 20_000 else 17 if t >= 5_000 else 13 if t >= 1_000 else 9 if t >= 200 else 5
            reasons.append(f"Google Trends ~{m.get('approx_traffic', '?')} buscas → {v}")
        elif source == "wikipedia":
            r = float(m.get("growth_ratio") or 0)
            v = 25 if r >= 3 else 20 if r >= 2 else 15 if r >= 1.5 else 10 if r >= 1.2 else 5
            reasons.append(f"Wikipedia 7d vs 21d = {r:.2f}x → {v}")
        elif source == "google_news":
            v = 8
            reasons.append("Cobertura recente na imprensa → 8")
        else:
            v = 5
            reasons.append(f"Evidência manual ({source}) → 5")
        best = max(best, v)
    return InterestSuggestion(best, "; ".join(reasons))
