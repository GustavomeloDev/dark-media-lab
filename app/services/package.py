"""Pacote JSON: pauta + fontes + afirmações + ganchos + roteiro, gravados numa só transação.

Fluxo: `parse_package` (só o texto) -> `check_package` (contra o banco) -> `save_package`.
A prévia usa os dois primeiros; a gravação repete os três. Nada do que o pacote diz pode marcar
afirmação como verificada nem aprovar roteiro: isso é sempre humano.
"""
import json
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import CLAIM_KINDS, FORMATS, SOURCE_KINDS
from app.domain.hooks import STRUCTURES, lint_hook
from app.domain.production import production_warnings
from app.domain.scripts import PRESETS, check_script
from app.models import Channel, Claim, Opportunity, Pauta, Source
from app.schemas import SourceForm
from app.services.content import fields_from_opportunity, pauta_key, stage_hooks, stage_script
from app.services.generation import (SCENE_INSTRUCTIONS, SYSTEM_PROMPT, ClaimItem, HookItem, SceneItem, ScriptPayload,
                                     beats_text)

MAX_SOURCES, MAX_CLAIMS, MAX_HOOKS, MAX_SCENES = 30, 60, 30, 60
MAX_PROBLEMS = 20
EXCERPT_LABEL = "Trecho informado pela IA, conferir"
OPINION = "opiniao"


class PackageError(ValueError):
    """Pacote recusado: nada foi gravado. `links` aponta para registros já existentes."""

    def __init__(self, problems: list[str], links: list[tuple[str, str]] = ()):
        super().__init__("; ".join(problems))
        self.problems, self.links = problems, list(links)


# ---------------------------------------------------------------- schemas
def _single_line(v: str) -> str:
    # splitlines() reconhece os mesmos separadores usados ao ler os fatos-chave (um por linha),
    # inclusive U+2028 e U+0085, que um teste de "\n" deixaria passar.
    if len(v.splitlines()) > 1:
        raise ValueError("não pode ter quebra de linha")
    return v


def _one_of(choices) -> AfterValidator:
    def check(v: str) -> str:
        if v not in choices:
            raise ValueError(f"valor “{v[:40]}” não aceito; use um destes: {', '.join(choices)}")
        return v
    return AfterValidator(check)


Line = Annotated[str, AfterValidator(_single_line)]
# Campo desconhecido é erro (D1): ignorar esconderia erro de digitação e tentativa de aprovar algo.
STRICT = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PackagePauta(BaseModel):
    model_config = STRICT
    title: Line = Field(min_length=3, max_length=300)
    angle: str = ""
    format: Annotated[str, _one_of(FORMATS)] = "short_narrado"
    series: Line = Field(default="", max_length=200)
    priority: int | None = Field(default=None, ge=1, le=5)
    notes: str = ""


class PackageSource(SourceForm):
    model_config = STRICT
    id: Line = Field(min_length=1, max_length=40)
    title: Line = Field(min_length=2, max_length=300)
    url: Line = Field(default="", max_length=1000)
    kind: Annotated[str, _one_of(SOURCE_KINDS)] = "outro"


class PackageClaim(ClaimItem):
    model_config = STRICT
    kind: Annotated[str, _one_of(CLAIM_KINDS)]
    source: str = ""
    excerpt: Line = Field(default="", max_length=500)


class PackageHook(HookItem):
    model_config = STRICT
    text: Line = Field(min_length=3, max_length=400)
    structure: Annotated[str, _one_of([*STRUCTURES, "manual"])] = "manual"
    selected: StrictBool = False


class PackageScene(SceneItem):
    model_config = STRICT
    beat: Line = Field(min_length=1, max_length=60)
    transition: str = Field(default="", max_length=120)


class PackageScript(ScriptPayload):
    model_config = STRICT
    preset: Annotated[str, _one_of(PRESETS)]
    title: Line = Field(min_length=3, max_length=300)
    alt_titles: list[Annotated[Line, Field(max_length=300)]] = Field(default_factory=list, max_length=5)
    scenes: list[PackageScene] = Field(min_length=1, max_length=MAX_SCENES)

    @model_validator(mode="before")
    @classmethod
    def only_main_blocks(cls, data):
        for name in ("hooks", "claims"):
            if isinstance(data, dict) and name in data:
                raise ValueError(f"remova “{name}” daqui: use só o bloco principal “{name}” do pacote")
        return data


class Package(BaseModel):
    model_config = STRICT
    version: Literal[1]
    channel: str = Field(min_length=1, max_length=60)
    pauta: PackagePauta
    sources: list[PackageSource] = Field(min_length=1, max_length=MAX_SOURCES)
    claims: list[PackageClaim] = Field(min_length=1, max_length=MAX_CLAIMS)
    hooks: list[PackageHook] = Field(min_length=1, max_length=MAX_HOOKS)
    script: PackageScript

    @property
    def key_facts(self) -> list[str]:
        """Derivados das afirmações: assim todo fato-chave passa pela checagem humana."""
        return [c.text for c in self.claims if c.kind != OPINION]

    @property
    def selected_hook(self) -> PackageHook:
        return next(h for h in self.hooks if h.selected)

    def source_note(self, source: PackageSource) -> str:
        """Nota da fonte + trechos a conferir (não há coluna própria para o trecho)."""
        excerpts = [f"{EXCERPT_LABEL}: “{c.excerpt}” — afirmação: {c.text}"
                    for c in self.claims if c.source == source.id and c.excerpt]
        return "\n".join(([source.note] if source.note else []) + excerpts)


# ---------------------------------------------------------------- leitura e mensagens
HINTS = {"key_facts": "os fatos-chave são montados a partir de “claims”; remova este campo",
         **dict.fromkeys(("verified", "status", "approved_by", "approved_at"),
                         "só você define isso, dentro do aplicativo; remova este campo")}


def _where(loc) -> str:
    out = ""
    for part in loc:
        out += f" ({part + 1}º item)" if isinstance(part, int) else (" › " if out else "") + str(part)[:60]
    return out or "pacote"


def _explain(err: dict) -> str:
    kind, ctx = err["type"], err.get("ctx") or {}
    if kind == "value_error":
        return str(ctx["error"])
    if kind == "extra_forbidden":
        return HINTS.get(str(err["loc"][-1]), "campo desconhecido; confira o nome ou remova")
    if kind == "string_too_short":
        return "não pode ficar vazio" if ctx["min_length"] == 1 else f"precisa de pelo menos {ctx['min_length']} caracteres"
    if kind == "string_too_long":
        return f"passa do limite de {ctx['max_length']} caracteres"
    if kind == "too_short":
        return f"precisa de pelo menos {ctx['min_length']} item"
    if kind == "too_long":
        return f"passa do limite de {ctx['max_length']} itens"
    if kind == "greater_than_equal":
        return f"o mínimo é {ctx['ge']:g}"
    if kind == "less_than_equal":
        return f"o máximo é {ctx['le']:g}"
    return {"missing": "campo obrigatório ausente", "string_type": "precisa ser um texto entre aspas",
            "list_type": "precisa ser uma lista [ ]", "bool_type": "precisa ser true ou false, sem aspas",
            "literal_error": "versão não aceita; use 1",
            "model_type": "precisa ser um bloco { }", "model_attributes_type": "precisa ser um bloco { }",
            }.get(kind, "precisa ser um número válido" if kind.startswith(("int_", "float_", "finite")) else "valor inválido")


class _DuplicateKey(ValueError):
    pass


def _no_duplicates(pairs: list[tuple]) -> dict:
    out = {}
    for k, v in pairs:
        if k in out:
            raise _DuplicateKey(k)
        out[k] = v
    return out


def _no_constants(name: str):
    raise _BadConstant(name)


class _BadConstant(ValueError):
    pass


_BAD_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f\ud800-\udfff]")
_FENCE = re.compile(r"\A```[A-Za-z]*\s*(.*?)\s*```\Z", re.DOTALL)


def _bad_characters(data) -> list[str]:
    """Locais com caracteres de controle ou substitutos inválidos (sem recursão)."""
    found, stack = [], [((), data)]
    while stack:
        loc, node = stack.pop()
        if isinstance(node, dict):
            for k, v in node.items():
                if _BAD_CHARS.search(k):
                    found.append(loc)
                stack.append(((*loc, k), v))
        elif isinstance(node, list):
            stack.extend(((*loc, i), v) for i, v in enumerate(node))
        elif isinstance(node, str) and _BAD_CHARS.search(node):
            found.append(loc)
    return [f"{_BAD_CHARS.sub('?', _where(loc))}: contém caracteres de controle ou inválidos" for loc in reversed(found)]


def _load(text: str) -> object:
    text = text.strip().removeprefix("\ufeff").strip()
    if not text:
        raise PackageError(["Cole o JSON do pacote."])
    if m := _FENCE.match(text):
        text = m.group(1)
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
    except _DuplicateKey as e:
        key = _BAD_CHARS.sub("?", str(e))[:60]
        raise PackageError([f"A chave “{key}” aparece mais de uma vez no mesmo bloco. Deixe só uma."]) from None
    except _BadConstant as e:
        raise PackageError([f"JSON inválido: {e} não é um número aceito."]) from None
    except json.JSONDecodeError as e:
        raise PackageError([f"JSON inválido na linha {e.lineno}, coluna {e.colno}. Confira se copiou a resposta "
                            "inteira, só o bloco que começa com { e termina com }."]) from None
    except (RecursionError, ValueError):  # aninhamento absurdo ou número com milhares de dígitos
        raise PackageError(["JSON inválido: estrutura ou número fora do esperado."]) from None


def _norm(text: str) -> str:
    return text.strip().lower()


def _repeated(values: list[str]) -> list[int]:
    """Posições (a partir de 0) cujo valor já apareceu antes."""
    return [i for i, v in enumerate(values) if v in values[:i]]


def _cross_checks(p: Package) -> list[str]:
    out = [f"sources ({i + 1}º item) › id: “{p.sources[i].id}” já foi usado por outra fonte"
           for i in _repeated([s.id for s in p.sources])]
    ids = {s.id for s in p.sources}
    for i, c in enumerate(p.claims, 1):
        at = f"claims ({i}º item)"
        if c.source and c.source not in ids:
            out.append(f"{at} › source: a fonte “{c.source[:40]}” não existe em “sources”")
        elif not c.source and (c.kind != OPINION or c.excerpt):
            out.append(f"{at} › source: informe o id da fonte" + (" do trecho" if c.kind == OPINION else ""))
        if c.kind != OPINION and not c.excerpt:
            out.append(f"{at} › excerpt: falta o trecho literal da fonte (obrigatório, exceto para {OPINION})")
        if "[" in c.excerpt and "verificar" in c.excerpt.lower():
            out.append(f"{at} › excerpt: é um marcador, não um trecho da fonte")
        if c.kind != OPINION and len(c.text.splitlines()) > 1:
            out.append(f"{at} › text: não pode ter quebra de linha (cada afirmação vira um fato-chave)")
    out += [f"claims ({i + 1}º item) › text: afirmação repetida" for i in _repeated([_norm(c.text) for c in p.claims])]
    out += [f"hooks ({i + 1}º item) › text: gancho repetido" for i in _repeated([_norm(h.text) for h in p.hooks])]
    if (n := sum(h.selected for h in p.hooks)) != 1:
        out.append(f"hooks: marque exatamente um gancho com “selected”: true (há {n})")
    return out


def _raise_if(problems: list[str]) -> None:
    if problems:
        extra = len(problems) - MAX_PROBLEMS
        raise PackageError(problems[:MAX_PROBLEMS] + ([f"… e mais {extra} problema(s)."] if extra > 0 else []))


def parse_package(text: str) -> Package:
    """Valida o texto colado, sem consultar o banco."""
    data = _load(text)
    _raise_if(_bad_characters(data))
    try:
        package = Package.model_validate(data)
    except ValidationError as e:
        problems = [f"{_where(err['loc'])}: {_explain(err)}" for err in e.errors(include_url=False)]
    else:
        problems = _cross_checks(package)
    _raise_if(problems)
    return package


# ---------------------------------------------------------------- conferência com o banco
def check_package(db: Session, p: Package, channel_slug: str, opportunity_id: int | None = None,
                  own_id: int | None = None) -> tuple[Channel, Opportunity | None]:
    """Confere canal, duplicata e oportunidade com o que está NO BANCO agora.

    `populate_existing` relê as colunas mesmo que o objeto já esteja na sessão: ela usa
    expire_on_commit=False e poderia devolver um objeto desatualizado."""
    if p.channel != channel_slug:
        raise PackageError([f"channel: o JSON é do canal “{p.channel}”, mas o canal escolhido na tela é “{channel_slug}”"])
    fresh = {"populate_existing": True}
    channel = db.scalar(select(Channel).where(Channel.slug == p.channel).execution_options(**fresh))
    if channel is None or not channel.active:
        raise PackageError([f"channel: o canal “{p.channel}” não existe ou está inativo"])

    opp = None
    if opportunity_id is not None:
        opp = db.get(Opportunity, opportunity_id, populate_existing=True)
        if opp is None:
            raise PackageError([f"A oportunidade #{opportunity_id} não existe."])
        if opp.status != "aberta":
            links = [(f"/pautas/{pid}", f"Abrir a pauta #{pid}") for pid in db.scalars(
                select(Pauta.id).where(Pauta.opportunity_id == opp.id, Pauta.id != (own_id or 0)))]
            reason = "já virou pauta" if opp.status == "virou_pauta" else "foi descartada"
            raise PackageError([f"A oportunidade #{opp.id} {reason}."], links)
        if opp.channel_id != channel.id:
            raise PackageError([f"channel: a oportunidade #{opp.id} é de outro canal"])

    key = pauta_key(channel.id, p.pauta.title)
    for pid, title in db.execute(select(Pauta.id, Pauta.title).where(Pauta.channel_id == channel.id)):
        if pid != own_id and pauta_key(channel.id, title) == key:
            raise PackageError(["Já existe uma pauta com este título neste canal. Para importar, mude o título "
                                "em pauta › title."], [(f"/pautas/{pid}", f"Abrir a pauta existente (#{pid})")])
    return channel, opp


def package_warnings(p: Package, wps: float, preset: str = "") -> list[str]:
    """Avisos da prévia: não impedem a gravação."""
    out = []
    if preset and preset != p.script.preset:
        out.append(f"A duração do JSON ({PRESETS[p.script.preset].label}) é diferente da escolhida na tela.")
    used = {c.source for c in p.claims}
    for s in p.sources:
        if s.id not in used:
            out.append(f"Fonte “{s.title}”: nenhuma afirmação usa.")
        if not s.url:
            out.append(f"Fonte “{s.title}”: sem link. Confira o trecho no material original.")
    out += [f"Afirmação “{c.text}”: o trecho é igual à afirmação. Confirme se é mesmo literal."
            for c in p.claims if c.excerpt and _norm(c.excerpt) == _norm(c.text)]
    if not p.key_facts:
        out.append("Só há opiniões: a pauta ficará sem fatos-chave.")
    hook = p.selected_hook.text
    if _norm(hook).rstrip(".!?…") not in _norm(p.script.scenes[0].narration):
        out.append("A primeira cena não usa o gancho escolhido.")
    out += [f"Gancho “{h.text}”: {flag}" for h in p.hooks for flag in lint_hook(h.text, h.structure)]
    return out + production_warnings(p.script.scenes) + check_script(p.script.scenes, p.script.preset, wps)


# ---------------------------------------------------------------- gravação
def save_package(db: Session, p: Package, channel_slug: str, opportunity_id: int | None, wps: float) -> Pauta:
    """Grava tudo numa transação; qualquer erro desfaz tudo."""
    try:
        channel, _ = check_package(db, p, channel_slug, opportunity_id)
        pauta = Pauta(channel_id=channel.id, title=p.pauta.title, angle=p.pauta.angle, format=p.pauta.format,
                      series=p.pauta.series, status="roteiro", priority=p.pauta.priority or 3,
                      notes=p.pauta.notes, key_facts="\n".join(p.key_facts))
        db.add(pauta)
        db.flush()  # a primeira escrita obtém a trava do SQLite: daqui em diante ninguém mais grava
        # Confere DE NOVO com a trava: outro envio pode ter criado a pauta ou usado a oportunidade.
        channel, opp = check_package(db, p, channel_slug, opportunity_id, own_id=pauta.id)
        pauta.channel_id = channel.id
        if opp:
            inherited = fields_from_opportunity(opp)
            pauta.opportunity_id = opp.id
            pauta.priority = p.pauta.priority or inherited["priority"]
            pauta.notes = "\n".join(n for n in (inherited["notes"], p.pauta.notes) if n)
            opp.status = "virou_pauta"
        sources = {s.id: Source(pauta=pauta, title=s.title, url=s.url, kind=s.kind, note=p.source_note(s))
                   for s in p.sources}
        db.add_all(sources.values())
        db.add_all(Claim(pauta=pauta, text=c.text, kind=c.kind, verified=False, source=sources.get(c.source))
                   for c in p.claims)
        for saved, item in zip(stage_hooks(db, pauta, [(h.text, h.structure) for h in p.hooks], "ia"), p.hooks, strict=True):
            saved.selected = item.selected
        if opp:  # depois dos do pacote: em caso de texto igual, vale o do pacote
            stage_hooks(db, pauta, [(h, "manual") for h in opp.hooks], "radar")
        # O escolhido vem primeiro: o roteiro guarda só os 10 primeiros.
        hooks = [h.text for h in sorted(p.hooks, key=lambda h: not h.selected)]
        stage_script(db, pauta, p.script.preset, p.script.model_copy(update={"hooks": hooks}), "importado", wps)
        db.commit()
        return pauta
    except BaseException:
        db.rollback()
        raise


# ---------------------------------------------------------------- prompt
def _template(channel_slug: str, preset_key: str) -> str:
    return json.dumps({
        "version": 1, "channel": channel_slug,
        "pauta": {"title": "...", "angle": "...", "format": "short_narrado", "series": "", "notes": ""},
        "sources": [{"id": "f1", "title": "...", "url": "https://...", "kind": "imprensa", "note": ""}],
        "claims": [{"text": "...", "kind": "fato", "source": "f1", "excerpt": "trecho literal copiado da fonte"}],
        "hooks": [{"text": "...", "structure": "pergunta", "selected": True},
                  {"text": "...", "structure": "contradicao", "selected": False}],
        "script": {"preset": preset_key, "title": "...", "alt_titles": ["..."],
                   "scenes": [{"beat": "...", "narration": "...", "on_screen_text": "título\ndetalhe", "retention_reason": "...",
                               "visual_description": "...", "image_prompt": "...", "video_prompt": "...",
                               "camera": "...", "sfx": "...", "transition": "...", "target_seconds": 3}],
                   "cta": "...", "description": "...", "hashtags": ["#..."], "pinned_comment": "...",
                   "music": "...", "editing_notes": "..."},
    }, ensure_ascii=False, indent=1)


def package_prompt(channel: Channel, preset_key: str, wps: float, theme: str = "",
                   opp: Opportunity | None = None) -> str:
    parts = [SYSTEM_PROMPT, f"CANAL: {channel.name} — {channel.niche}\nOBJETIVO EDITORIAL: {channel.editorial_goal}\n"
                            f"DIRETRIZES DO CANAL:\n{channel.guidelines}"]
    if opp:
        evidence = "\n".join(f"- {e.url} {e.note}".strip() for e in opp.evidence) or "- (nenhuma)"
        hooks = "\n".join(f"- {h}" for h in opp.hooks) or "- (nenhum)"
        parts.append(f"OPORTUNIDADE: {opp.subject}\nTÍTULO SUGERIDO: {opp.suggested_title or '(nenhum)'}\n"
                     f"ÂNGULO: {opp.angle or '(não definido)'}\nPOR QUE INTERESSA: {opp.why_interest or '(não informado)'}\n"
                     f"LINKS JÁ ENCONTRADOS (abra antes de usar):\n{evidence}\nGANCHOS JÁ PENSADOS:\n{hooks}")
    parts.append(f"TEMA: {theme or (opp.subject if opp else '[ESCREVA O TEMA AQUI]')}")
    parts.append("""FONTES — leia com atenção:
- Use SOMENTE fontes que você realmente abriu e leu nesta conversa, ou que eu colei aqui. Não use a memória como fonte.
- Se não conseguir abrir uma fonte (ou não tiver acesso à internet), DIGA ISSO em texto, fora do JSON, e não use essa fonte. Nunca invente link, título, versículo ou trecho.
- Se sem ela faltar material para o vídeo, não entregue o JSON: explique o que falta.
- "excerpt" é o trecho LITERAL da fonte, no idioma original, copiado sem mudar nada, em uma linha só e com até 500 caracteres. Vou procurá-lo na página com Ctrl+F.""")
    parts.append(f"""TAREFA: entregue um pacote completo para um vídeo de {PRESETS[preset_key].label} (vertical 9:16), narração a ~{wps} palavras/s.
BATIDAS E TEMPOS (uma cena por batida, nesta ordem):
{beats_text(preset_key, wps)}

{SCENE_INSTRUCTIONS.strip()}

claims: liste CADA afirmação factual do vídeo, uma por item e sem quebra de linha. Todas, menos "{OPINION}", precisam de "source" (id da fonte) e "excerpt". Elas serão conferidas por uma pessoa; não diga que estão verificadas.
hooks: 10 aberturas com estruturas diferentes e exatamente uma com "selected": true, usada na narração da primeira cena.
script: alt_titles (até 5), cta ligado ao tema, description, hashtags (3 a 6), pinned_comment (com pergunta), music (estilo, sem citar faixas) e editing_notes.

VALORES ACEITOS
- pauta.format: {', '.join(FORMATS)}
- sources.kind: {', '.join(SOURCE_KINDS)}
- claims.kind: {', '.join(CLAIM_KINDS)}
- hooks.structure: {', '.join(STRUCTURES)}

LIMITES: {MAX_SOURCES} fontes, {MAX_CLAIMS} afirmações, {MAX_HOOKS} ganchos, {MAX_SCENES} cenas. Não acrescente nem repita campos.

Responda com UM único bloco JSON neste formato:
{_template(channel.slug, preset_key)}""")
    return "\n\n".join(parts)
