"""Limites do que vai para a produção do vídeo. Só geram avisos: nada é recusado nem cortado."""
import re

TITLE_MAX, DETAIL_MAX, PROMPT_WORDS = 30, 60, 45

_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u231A-\u23FF\u200D\u20E3\uFE0F]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_PROMPT_RULES = [(re.compile(pattern, re.IGNORECASE), message) for pattern, message in (
    (r"\bno\s+[a-z]", "usa “no …” (pode aparecer justamente isso)"),
    (r"\b9\s*:\s*16\b", "cita “9:16” (desnecessário)"),
    (r"\bsplit[\s-]?(screen|composition|image|view)\b|\bside[\s-]by[\s-]side\b|\b(left|right) half\b"
     r"|\bcomparison\b|\bversus\b|\bvs\b|\bbefore and after\b|\bcollage\b",
     "pede tela dividida ou comparação"),
    (r"\b(text|caption|words|letters|sign|label)\s+(saying|reading|that (says|reads))\b|\bwith (the )?(text|words)\b",
     "pede texto dentro da imagem"),
    (r"\bwarm gold\b|\b(teal|gold(en)?|silver|copper|amber)\b[\w\s-]{0,20}\b(grad(e|ing)|tones?|accents?|highlights?|palette)\b",
     "usa cor como estilo (pode virar objeto)"),
    (r"[ãõçáéíóúâêô]", "parece não estar em inglês"),
)]


def _screen_warnings(text: str) -> list[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    out = []
    for name, limit, line in zip(("título", "detalhe"), (TITLE_MAX, DETAIL_MAX), lines):
        if len(line) > limit:
            out.append(f"{name} na tela com {len(line)} caracteres (limite {limit})")
    if len(lines) > 2:
        out.append(f"texto na tela com {len(lines)} linhas (use 2: título e detalhe)")
    if _EMOJI.search(text):
        out.append("texto na tela com emoji (a fonte do vídeo não desenha)")
    return out


def _prompt_warnings(prompt: str) -> list[str]:
    if not prompt.strip():
        return ["sem prompt de imagem (a cena vira um cartão com texto)"]
    words = len(prompt.split())
    out = [f"tem {words} palavras (limite {PROMPT_WORDS})"] if words > PROMPT_WORDS else []
    out += [message for rule, message in _PROMPT_RULES if rule.search(prompt)]
    return ["o prompt de imagem " + ", ".join(out)] if out else []


def production_warnings(scenes: list) -> list[str]:
    """Uma linha por cena com avisos."""
    out = []
    for i, s in enumerate(scenes, 1):
        found = _screen_warnings(s.on_screen_text) + _prompt_warnings(s.image_prompt)
        if any(_CONTROL.search(t) for t in (s.narration, s.on_screen_text, s.image_prompt)):
            found.append("há caracteres de controle invisíveis (reescreva o trecho)")
        if found:
            out.append(f"Cena {i} ({s.beat}): {'; '.join(found)}.")
    return out
