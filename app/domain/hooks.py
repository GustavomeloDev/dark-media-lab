"""Máquina de Ganchos: estruturas, geração por template e checagens automáticas.

O modo template NÃO inventa fatos: ele reorganiza o tema, o detalhe e a virada
informados pelo usuário em 10 estruturas diferentes. O resultado é rascunho.
"""
import re
import unicodedata
from dataclasses import dataclass

STRUCTURES: dict[str, dict] = {
    # Observação: {tema} nunca vem logo após preposição ("em", "de"), para evitar
    # contrações erradas em português ("em a história"). Escreva o tema como
    # sujeito/objeto: "a história de Jonas", "o título de 2012".
    "curiosidade_incompleta": {
        "label": "Curiosidade incompleta",
        "templates": ["{tema_cap} tem um detalhe que quase ninguém percebe.",
                      "Existe uma parte dessa história que costuma ficar de fora: {tema}."],
    },
    "quebra_expectativa": {
        "label": "Quebra de expectativa",
        "templates": ["Todo mundo acha que conhece {tema}. Mas {detalhe}.",
                      "Parece só mais uma história sobre {tema}, até você saber que {detalhe}."],
    },
    "pergunta": {
        "label": "Pergunta intrigante",
        "templates": ["Por que quase ninguém fala que {detalhe}?",
                      "Você conhece {tema} de verdade?"],
    },
    "revelacao": {
        "label": "Revelação surpreendente",
        "templates": ["{detalhe_cap}. E isso muda a forma de ver {tema}.",
                      "Pouca gente sabe: {detalhe}."],
    },
    "contradicao": {
        "label": "Contradição",
        "templates": ["{tema_cap} parece simples. Os detalhes contam outra história.",
                      "A versão mais repetida sobre {tema} deixa algo importante de fora."],
    },
    "suspense": {
        "label": "Suspense",
        "templates": ["Tudo parecia decidido. Até que {virada}.",
                      "{tema_cap}: o que veio depois ninguém esperava."],
    },
    "identificacao": {
        "label": "Identificação emocional",
        "templates": ["Se você já se sentiu deslocado, {tema} vai falar direto com você.",
                      "No fundo, {tema} fala de algo que todo mundo já viveu."],
    },
    "impossivel": {
        "label": "História aparentemente impossível",
        "templates": ["Parece roteiro de filme: {detalhe}.",
                      "Se alguém te contasse que {detalhe}, você acreditaria?"],
    },
    "pouco_conhecida": {
        "label": "Informação pouco conhecida",
        "templates": ["{tema_cap}: quase ninguém conta que {detalhe}.",
                      "Raramente se conta isto: {detalhe}."],
    },
    "afirmacao_provocativa": {
        "label": "Afirmação provocativa (verdadeira)",
        "templates": ["{tema_cap} é mais surpreendente do que costuma ser contado.",
                      "Você provavelmente aprendeu {tema} pela metade."],
    },
}

RATING_CRITERIA = {
    "r_clarity": "Clareza",
    "r_curiosity": "Curiosidade",
    "r_impact": "Impacto",
    "r_originality": "Originalidade",
    "r_connection": "Conexão com o público",
    "r_coherence": "Coerência com a promessa",
}

# Expressões vazias ou de clickbait que exigem justificativa forte.
RISKY_PHRASES = [
    "voce nao vai acreditar", "ninguem te conta", "chocante", "isso vai mudar sua vida",
    "a verdade que escondem", "100% comprovado", "segredo que eles", "inacreditavel",
    "urgente", "todo mundo esta errado",
]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


# Palavras que podem ser minusculizadas no meio da frase. Qualquer outra (ex.: nomes
# próprios como "Jonas", "Corinthians") mantém a grafia digitada.
_LOWERABLE = {"ele", "ela", "eles", "elas", "o", "a", "os", "as", "um", "uma", "uns", "umas", "isso", "isto",
              "este", "esta", "esse", "essa", "seu", "sua", "seus", "suas", "foi", "era", "quase", "nem",
              "no", "na", "em", "de", "do", "da", "por", "para", "quando", "depois", "antes", "durante",
              "mesmo", "até", "só", "apenas", "existe", "existem", "há", "nenhum", "nenhuma", "todo", "toda"}


def _lower_first(text: str) -> str:
    if not text:
        return text
    first = text.split(" ", 1)[0]
    return text[0].lower() + text[1:] if first.lower() in _LOWERABLE else text


@dataclass
class HookDraft:
    text: str
    structure: str


def generate_template_hooks(tema: str, detalhe: str = "", virada: str = "", variant: int = 0) -> list[HookDraft]:
    tema = tema.strip().rstrip(".")
    if not tema:
        raise ValueError("Informe o tema do vídeo para gerar ganchos.")
    detalhe = (detalhe or "").strip().rstrip(".")
    virada = (virada or "").strip().rstrip(".")
    ctx = {
        "tema": tema,
        "tema_cap": tema[0].upper() + tema[1:],
        "detalhe": _lower_first(detalhe),
        "detalhe_cap": detalhe[0].upper() + detalhe[1:] if detalhe else "",
        "virada": _lower_first(virada),
    }
    out = []
    for key, spec in STRUCTURES.items():
        templates = spec["templates"]
        # escolhe um template cujos campos estejam disponíveis
        ordered = templates[variant % len(templates):] + templates[:variant % len(templates)]
        chosen = None
        for t in ordered:
            needs = set(re.findall(r"{(\w+)}", t))
            if all(ctx[n] for n in needs):
                chosen = t
                break
        if chosen:
            text = chosen.format(**ctx)
            out.append(HookDraft(text[0].upper() + text[1:], key))
    return out


def lint_hook(text: str, structure: str = "") -> list[str]:
    """Checagens automáticas (avisos, não bloqueios)."""
    flags = []
    words = len(text.split())
    if words > 22:
        flags.append(f"Longo ({words} palavras): ganchos curtos tendem a ser mais claros.")
    if words < 4:
        flags.append("Muito curto: pode faltar contexto.")
    n = _norm(text)
    for p in RISKY_PHRASES:
        if p in n:
            flags.append(f"Expressão de risco: “{p}”. Só use se o conteúdo cumprir a promessa.")
    letters = [c for c in text if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.5:
        flags.append("Excesso de maiúsculas.")
    if text.count("!") > 1:
        flags.append("Excesso de exclamações.")
    if structure == "pergunta" and "?" not in text:
        flags.append("Estrutura de pergunta sem ponto de interrogação.")
    if "{" in text or "}" in text:
        flags.append("Contém marcador não preenchido.")
    return flags
