"""Geração de ganchos e roteiros.

Três modos, todos produzindo os mesmos dados validados:
  1. template  — esqueleto determinístico a partir dos fatos informados (sem IA);
  2. ia        — Claude API com saída estruturada (JSON Schema);
  3. manual    — o sistema monta o prompt; você cola a resposta JSON de qualquer
                 assistente e ela é validada antes de entrar no banco.
"""
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.domain.enums import CLAIM_KINDS
from app.domain.facts import labeled_facts
from app.domain.production import DETAIL_MAX, PROMPT_WORDS, TITLE_MAX
from app.domain.hooks import STRUCTURES
from app.domain.scripts import PRESETS, word_budget

EDITORIAL_RULES = """REGRAS INEGOCIÁVEIS:
1. Nunca crie informações falsas. Use SOMENTE os fatos e fontes fornecidos; se algo essencial faltar, escreva [VERIFICAR: ...] no lugar.
2. Nunca copie roteiros ou frases de outros criadores.
3. Sem clickbait enganoso: toda promessa do gancho precisa ser cumprida no vídeo.
4. Diferencie texto bíblico, tradição religiosa e hipótese histórica; nunca apresente interpretação como fato comprovado.
5. Para notícias/resultados/dados atuais, use apenas o que está nas fontes, com datas.
6. Evite frases vazias e introduções longas. Cada trecho precisa dar um motivo para continuar assistindo.
7. Linguagem natural em português do Brasil."""

SYSTEM_PROMPT = ("Você é roteirista e diretor criativo de uma operação profissional de canais faceless "
                 "(YouTube Shorts, TikTok, Reels). Escreve com precisão factual, ritmo e retenção.\n\n"
                 + EDITORIAL_RULES)


# ---------- Validação (usada para IA e para importação manual) ----------
class HookItem(BaseModel):
    text: str = Field(min_length=3, max_length=400)
    structure: str = "manual"

    @field_validator("structure")
    @classmethod
    def known_structure(cls, v: str) -> str:
        return v if v in STRUCTURES else "manual"


class HooksPayload(BaseModel):
    hooks: list[HookItem] = Field(min_length=1, max_length=30)


class SceneItem(BaseModel):
    beat: str = Field(min_length=1, max_length=60)
    narration: str = Field(min_length=1)
    on_screen_text: str = ""
    retention_reason: str = ""
    visual_description: str = ""
    image_prompt: str = ""
    video_prompt: str = ""
    camera: str = ""
    sfx: str = ""
    transition: str = ""
    target_seconds: float = Field(default=0, ge=0, le=1500)


class ClaimItem(BaseModel):
    text: str = Field(min_length=3)
    kind: str = "fato"

    @field_validator("kind")
    @classmethod
    def known_kind(cls, v: str) -> str:
        return v if v in CLAIM_KINDS else "fato"


class ScriptPayload(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    alt_titles: list[str] = Field(default_factory=list, max_length=10)
    hooks: list[str] = Field(default_factory=list, max_length=15)
    scenes: list[SceneItem] = Field(min_length=1, max_length=60)
    cta: str = ""
    description: str = ""
    hashtags: list[str] = Field(default_factory=list, max_length=15)
    pinned_comment: str = ""
    music: str = ""
    editing_notes: str = ""
    claims: list[ClaimItem] = Field(default_factory=list)

    @field_validator("hashtags")
    @classmethod
    def norm_tags(cls, v: list[str]) -> list[str]:
        out = []
        for t in v:
            t = "#" + t.strip().lstrip("#").replace(" ", "")
            if len(t) > 1 and t.lower() not in [o.lower() for o in out]:
                out.append(t)
        return out


def parse_payload(model: type[BaseModel], data) -> BaseModel:
    """Valida dicionário/JSON e devolve mensagens de erro legíveis."""
    try:
        if isinstance(data, str):
            return model.model_validate_json(data.strip().removeprefix("```json").removesuffix("```").strip())
        return model.model_validate(data)
    except ValidationError as e:
        msgs = "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()[:6])
        raise ValueError(f"JSON inválido para importação — {msgs}") from e


# ---------- JSON Schema estrito (saída estruturada da API) ----------
def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_S = {"type": "string"}
HOOKS_SCHEMA = _obj({"hooks": {"type": "array", "items": _obj({"text": _S, "structure": {"type": "string", "enum": list(STRUCTURES)}})}})
SCRIPT_SCHEMA = _obj({
    "title": _S,
    "alt_titles": {"type": "array", "items": _S},
    "hooks": {"type": "array", "items": _S},
    "scenes": {"type": "array", "items": _obj({
        "beat": _S, "narration": _S, "on_screen_text": _S, "retention_reason": _S,
        "visual_description": _S, "image_prompt": _S, "video_prompt": _S, "camera": _S,
        "sfx": _S, "transition": _S, "target_seconds": {"type": "number"},
    })},
    "cta": _S, "description": _S, "hashtags": {"type": "array", "items": _S},
    "pinned_comment": _S, "music": _S, "editing_notes": _S,
    "claims": {"type": "array", "items": _obj({"text": _S, "kind": {"type": "string", "enum": list(CLAIM_KINDS)}})},
})


# ---------- Prompts ----------
FACTS_RULE = ("Os colchetes mostram o tipo e a situação da checagem de cada fato: servem para orientar você e não entram "
              "na narração. Não apresente tradição, hipótese ou item não verificado (ou sem checagem registrada) como "
              "fato comprovado.")


def _context(pauta) -> str:
    ch = pauta.channel
    facts = "\n".join(f"- [{label}] {fact}" for label, fact in labeled_facts(pauta)) or "- (nenhum fato informado)"
    sources = "\n".join(f"- [{s.kind}] {s.title} {s.url}".strip() for s in pauta.sources) or "- (nenhuma fonte cadastrada)"
    return (f"CANAL: {ch.name} — {ch.niche}\nOBJETIVO EDITORIAL: {ch.editorial_goal}\n"
            f"DIRETRIZES DO CANAL:\n{ch.guidelines}\n\n"
            f"PAUTA: {pauta.title}\nÂNGULO: {pauta.angle or '(não definido)'}\n"
            f"FATOS-CHAVE DA PAUTA:\n{facts}\n{FACTS_RULE}\n\nFONTES:\n{sources}\n")


def hooks_prompt(pauta, n: int = 10) -> str:
    structures = "\n".join(f"- {k}: {v['label']}" for k, v in STRUCTURES.items())
    return (_context(pauta) + f"\nTAREFA: escreva {n} ganchos de abertura (até ~20 palavras cada), "
            f"usando estruturas diferentes entre estas:\n{structures}\n"
            "Cada gancho deve ser verdadeiro à luz dos fatos acima e cumprível pelo vídeo. "
            'Responda em JSON: {"hooks": [{"text": "...", "structure": "<chave>"}]}')


SCENE_INSTRUCTIONS = (
    "Para cada cena entregue: narration (texto falado), on_screen_text, retention_reason (por que a pessoa continua "
    "assistindo neste ponto), visual_description, image_prompt, video_prompt, camera (movimento), sfx, transition, "
    "target_seconds.\n"
    f"- on_screen_text: duas linhas, separadas por \\n no JSON. 1ª: título de até {TITLE_MAX} caracteres. 2ª: detalhe de até "
    f"{DETAIL_MAX} caracteres (número, unidade ou ressalva). Sem emoji.\n"
    f"- image_prompt: EM INGLÊS, até {PROMPT_WORDS} palavras, começando pelo assunto principal. Uma única cena simples, sem tela "
    "dividida nem comparação. Descreva só o que deve aparecer: não escreva \"no ...\", \"9:16\", texto dentro da imagem "
    "nem cor como metáfora ou estilo (\"warm gold\" vira ouro na imagem).\n"
    "- video_prompt: EM INGLÊS, detalhado: assunto, ambiente, iluminação, composição, estilo cinematográfico realista, "
    "vertical 9:16, consistência de personagens.\n")


def beats_text(preset_key: str, wps: float) -> str:
    preset = PRESETS[preset_key]
    return "\n".join(
        f"- {b}: ~{round(preset.target_s * f, 1)}s (~{word_budget(preset.target_s * f, wps)} palavras)"
        for b, f in preset.beats)


def script_prompt(pauta, preset_key: str, wps: float, hook_text: str = "") -> str:
    preset = PRESETS[preset_key]
    hook_line = f"\nGANCHO ESCOLHIDO (use na primeira cena): {hook_text}\n" if hook_text else ""
    return (_context(pauta) + hook_line +
            f"\nTAREFA: escreva um roteiro de {preset.label} (formato vertical 9:16), narração a ~{wps} palavras/s.\n"
            f"BATIDAS E TEMPOS (uma cena por batida, nesta ordem):\n{beats_text(preset_key, wps)}\n\n"
            + SCENE_INSTRUCTIONS +
            "Entregue também: title, alt_titles (5), hooks (10 aberturas alternativas), cta contextual, description, "
            "hashtags (3 a 6, específicas do assunto), pinned_comment (com pergunta que estimule comentários), "
            "music (estilo de trilha, sem citar faixas protegidas), editing_notes (direção de edição).\n"
            "claims: liste CADA afirmação factual do roteiro, classificada em kind "
            f"({', '.join(CLAIM_KINDS)}), para checagem humana.\nResponda somente em JSON.")


def manual_prompt(user_prompt: str) -> str:
    return SYSTEM_PROMPT + "\n\n" + user_prompt
