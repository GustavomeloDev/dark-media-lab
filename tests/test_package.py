"""Pacote JSON: leitura, validação e gravação numa só transação (serviço, sem a tela)."""
import copy
import json
import threading
from pathlib import Path

import pytest
from sqlalchemy import event, func, select, text

from app.db import Base
from app.domain.scripts import PRESETS
from app.models import Channel, Claim, Evidence, Opportunity, Pauta, Script
from app.services import package as pk

from .test_web_flow import bible

BIBLE = "biblia-fe-misterios"
EXAMPLE = json.loads((Path(__file__).parents[1] / "docs" / "exemplo_pacote.json").read_text(encoding="utf-8"))
MISSING = object()


def pack(path: str = "", value=None) -> dict:
    """Cópia do exemplo com um campo trocado (ou removido, com MISSING). Ex.: "claims.0.kind"."""
    data = copy.deepcopy(EXAMPLE)
    if path:
        *parents, last = [int(p) if p.isdigit() else p for p in path.split(".")]
        node = data
        for p in parents:
            node = node[p]
        if value is MISSING:
            del node[last]
        else:
            node[last] = value
    return data


def dumps(data) -> str:
    return json.dumps(data, ensure_ascii=False)


def problems(data) -> list[str]:
    with pytest.raises(pk.PackageError) as e:
        pk.parse_package(data if isinstance(data, str) else dumps(data))
    return e.value.problems


def snapshot(app) -> dict:
    """Conteúdo de todas as tabelas, lido por outra conexão."""
    with app.state.db.engine.connect() as c:
        return {t.name: [tuple(r) for r in c.execute(t.select())] for t in Base.metadata.sorted_tables}


def save(db, data=None, opp=None, wps=2.5):
    return pk.save_package(db, pk.parse_package(dumps(data or EXAMPLE)), BIBLE, opp, wps)


def make_opp(db, **extra) -> Opportunity:
    o = Opportunity(**{"channel_id": bible(db).id, "subject": "Jonas", "category": "ALTO_POTENCIAL", "score_total": 72,
                       "hooks": ["Gancho do radar", "a bíblia não diz que foi uma baleia.  "], **extra})
    db.add(o)
    db.commit()
    return o


# ---------------------------------------------------------------- leitura do JSON
@pytest.mark.parametrize("wrap", ["{}", "```json\n{}\n```", "```\n{}\n```", "  \r\n{}\r\n ", "\ufeff{}", "```JSON {} ```"])
def test_accepts_plain_or_fenced_json(wrap):
    assert pk.parse_package(wrap.replace("{}", dumps(EXAMPLE))).channel == BIBLE


@pytest.mark.parametrize("where,old,new", [
    ("raiz", '"version": 1,', '"version": 1, "version": 1,'),
    ("pauta", '"angle":', '"title": "Outro título", "angle":'),
    ("fonte", '"id": "f1",', '"id": "f0", "id": "f1",'),
    ("cena", '"beat": "Hook inicial",', '"beat": "x", "beat": "Hook inicial",'),
])
def test_duplicate_keys_are_refused_at_any_level(where, old, new):
    raw = dumps(EXAMPLE)
    assert raw.count(old) == 1
    [p] = problems(raw.replace(old, new))
    key = new.split('"')[1]
    assert p == f"A chave “{key}” aparece mais de uma vez no mesmo bloco. Deixe só uma."


@pytest.mark.parametrize("raw,expected", [
    ("", "Cole o JSON"), ("   ", "Cole o JSON"), ('{"version": 1,', "linha 1, coluna"),
    ("Aqui está:\n{}", "linha 1, coluna 1"), ('{"version": NaN}', "NaN não é um número aceito"),
    ('{"version": -Infinity}', "-Infinity não é um número"), ("[" * 200_000, "JSON inválido"),
    ('{"version": ' + "9" * 5000 + "}", "JSON inválido"), ("[]", "precisa ser um bloco { }"), ("null", "bloco { }")])
def test_malformed_json_has_a_clear_message(raw, expected):
    [p] = problems(raw)
    assert expected in p


def test_control_characters_and_broken_unicode_are_refused_with_the_place():
    assert problems(pack("script.scenes.1.narration", "fala\x00")) == [
        "script › scenes (2º item) › narration: contém caracteres de controle ou inválidos"]
    raw = dumps(EXAMPLE).replace("Jonas embarcou em Jope rumo a Társis", r"abc\ud800", 1)
    assert "claims (1º item) › text" in problems(raw)[0]
    assert "caracteres de controle" in problems({"a\x07": "x\x07"})[0]


# ---------------------------------------------------------------- regras de validação
LONG = "x" * 1001
RULES = [
    ("version", 2, "version: versão não aceita; use 1"),
    ("version", MISSING, "version: campo obrigatório ausente"),
    ("pauta.title", "ab", "pauta › title: precisa de pelo menos 3 caracteres"),
    ("pauta.title", "     ", "pauta › title: precisa de pelo menos 3 caracteres"),
    ("pauta.title", "x" * 301, "pauta › title: passa do limite de 300 caracteres"),
    ("pauta.title", 123, "pauta › title: precisa ser um texto entre aspas"),
    ("pauta.title", "duas\nlinhas", "pauta › title: não pode ter quebra de linha"),
    ("pauta.series", "x" * 201, "pauta › series: passa do limite de 200 caracteres"),
    ("pauta.priority", 6, "pauta › priority: o máximo é 5"),
    ("pauta.priority", 0, "pauta › priority: o mínimo é 1"),
    ("pauta.format", "curta", "pauta › format: valor “curta” não aceito; use um destes: short_narrado"),
    ("pauta.key_facts", ["x"], "pauta › key_facts: os fatos-chave são montados a partir de “claims”"),
    ("pauta.status", "publicada", "pauta › status: só você define isso"),
    ("extra", 1, "extra: campo desconhecido"),
    ("sources", [], "sources: precisa de pelo menos 1 item"),
    ("sources", {}, "sources: precisa ser uma lista [ ]"),
    ("sources.0.url", "ftp://x", "sources (1º item) › url: URL deve começar com http"),
    ("sources.0.url", "javascript:alert(1)", "sources (1º item) › url: URL deve começar com http"),
    ("sources.0.url", "https://" + LONG, "sources (1º item) › url: passa do limite de 1000 caracteres"),
    ("sources.0.kind", "blog", "sources (1º item) › kind: valor “blog” não aceito"),
    ("sources.0.id", " ", "sources (1º item) › id: não pode ficar vazio"),
    ("sources.1.id", "f1", "sources (2º item) › id: “f1” já foi usado por outra fonte"),
    ("claims", [], "claims: precisa de pelo menos 1 item"),
    ("claims.0.kind", "tradicao religiosa", "claims (1º item) › kind: valor “tradicao religiosa” não aceito"),
    ("claims.0.kind", MISSING, "claims (1º item) › kind: campo obrigatório ausente"),
    ("claims.0.verified", True, "claims (1º item) › verified: só você define isso"),
    ("claims.0.source", "f9", "claims (1º item) › source: a fonte “f9” não existe em “sources”"),
    ("claims.0.source", MISSING, "claims (1º item) › source: informe o id da fonte"),
    ("claims.0.excerpt", MISSING, "claims (1º item) › excerpt: falta o trecho literal da fonte"),
    ("claims.0.excerpt", "   ", "claims (1º item) › excerpt: falta o trecho literal da fonte"),
    ("claims.0.excerpt", "a\nb", "claims (1º item) › excerpt: não pode ter quebra de linha"),
    ("claims.0.excerpt", "x" * 501, "claims (1º item) › excerpt: passa do limite de 500 caracteres"),
    ("claims.0.excerpt", "[VERIFICAR: não abri]", "claims (1º item) › excerpt: é um marcador"),
    ("claims.2.excerpt", "trecho", "claims (3º item) › source: informe o id da fonte do trecho"),
    ("claims.1.text", "  JONAS embarcou em Jope rumo a TÁRSIS ", "claims (2º item) › text: afirmação repetida"),
    ("hooks", [], "hooks: precisa de pelo menos 1 item"),
    ("hooks.0.structure", "inventada", "hooks (1º item) › structure: valor “inventada” não aceito"),
    ("hooks.0.selected", False, "hooks: marque exatamente um gancho com “selected”: true (há 0)"),
    ("hooks.1.selected", True, "hooks: marque exatamente um gancho com “selected”: true (há 2)"),
    ("hooks.0.selected", "true", "hooks (1º item) › selected: precisa ser true ou false, sem aspas"),
    ("hooks.1.text", "a bíblia não diz que foi uma BALEIA.", "hooks (2º item) › text: gancho repetido"),
    ("hooks.1.text", "duas\nlinhas", "hooks (2º item) › text: não pode ter quebra de linha"),
    ("script.preset", "1h", "script › preset: valor “1h” não aceito"),
    ("script.status", "aprovado", "script › status: só você define isso"),
    ("script.approved_by", "eu", "script › approved_by: só você define isso"),
    ("script.hooks", ["x"], "script: remova “hooks” daqui"),
    ("script.claims", [], "script: remova “claims” daqui"),
    ("script.alt_titles", ["título"] * 6, "script › alt_titles: passa do limite de 5 itens"),
    ("script.scenes", [], "script › scenes: precisa de pelo menos 1 item"),
    ("script.scenes.0.narration", "  ", "script › scenes (1º item) › narration: não pode ficar vazio"),
    ("script.scenes.0.beat", "x" * 61, "script › scenes (1º item) › beat: passa do limite de 60 caracteres"),
    ("script.scenes.0.transition", "x" * 121, "script › scenes (1º item) › transition: passa do limite de 120"),
    ("script.scenes.0.target_seconds", "rápido", "script › scenes (1º item) › target_seconds: precisa ser um número"),
    ("script.scenes.0.target_seconds", 10 ** 400, "script › scenes (1º item) › target_seconds: "),
    ("script.scenes.0.duracao", 3, "script › scenes (1º item) › duracao: campo desconhecido"),
]


@pytest.mark.parametrize("path,value,expected", RULES, ids=[f"{p}-{i}" for i, (p, *_) in enumerate(RULES)])
def test_each_rule_refuses_with_place_and_reason(path, value, expected):
    assert problems(pack(path, value))[0].startswith(expected)


@pytest.mark.parametrize("sep", ["\n", "\r\n", "\x85", "\u2028", "\u2029"])
def test_line_break_in_a_claim_is_refused_except_for_opinions(sep):
    assert problems(pack("claims.0.text", f"Primeira{sep}Segunda")) == [
        "claims (1º item) › text: não pode ter quebra de linha (cada afirmação vira um fato-chave)"]
    pk.parse_package(dumps(pack("claims.2.text", f"Primeira{sep}Segunda")))


@pytest.mark.parametrize("block,limit", [("sources", pk.MAX_SOURCES), ("claims", pk.MAX_CLAIMS),
                                         ("hooks", pk.MAX_HOOKS), ("script.scenes", pk.MAX_SCENES)])
def test_maximum_number_of_items(block, limit):
    def with_items(n):
        base = EXAMPLE["script"]["scenes"][0] if block == "script.scenes" else EXAMPLE[block][0]
        items = [dict(base) for _ in range(n)]
        for i, item in enumerate(items):
            if block == "sources":
                item["id"] = f"f{i + 1}"
            elif block != "script.scenes":
                item["text"] = f"Item número {i}"
            if block == "hooks":
                item["selected"] = i == 0
        return pack(block, items)
    pk.parse_package(dumps(with_items(limit)))
    assert problems(with_items(limit + 1)) == [f"{block.replace('.', ' › ')}: passa do limite de {limit} itens"]


def test_all_problems_are_listed_up_to_a_limit():
    data = pack("claims", [{"text": f"Afirmação {i}", "kind": "fato"} for i in range(15)])  # 2 problemas cada
    found = problems(data)
    assert len(found) == pk.MAX_PROBLEMS + 1 and found[-1] == "… e mais 10 problema(s)."


# ---------------------------------------------------------------- avisos da prévia
def test_warnings_do_not_block():
    clean = pk.package_warnings(pk.parse_package(dumps(EXAMPLE)), 2.5, "15-30s")
    assert [w for w in clean if "sem link" not in w] == []
    data = pack("sources", [*EXAMPLE["sources"], {"id": "f3", "title": "Fonte solta", "url": "https://x.example"}])
    data["script"]["scenes"][0]["narration"] = "[VERIFICAR: data] Outra abertura."
    data["claims"][0]["excerpt"] = data["claims"][0]["text"]
    text = "\n".join(pk.package_warnings(pk.parse_package(dumps(data)), 2.5, "60-90s"))
    for expected in ("diferente da escolhida na tela", "“Fonte solta”: nenhuma afirmação usa", "sem link",
                     "igual à afirmação", "não usa o gancho escolhido", "ainda há marcadores"):
        assert expected in text


# ---------------------------------------------------------------- gravação
def test_saves_everything_linked_unverified_and_as_draft(app, client, db):
    p = save(db)
    db.expire_all()
    p = db.get(Pauta, p.id)
    assert (p.title, p.status, p.priority, p.opportunity_id) == (EXAMPLE["pauta"]["title"], "roteiro", 3, None)
    assert p.channel.slug == BIBLE
    # fatos-chave = afirmações que não são opinião
    assert p.key_facts == "Jonas embarcou em Jope rumo a Társis\nO texto fala em um grande peixe"
    assert p.fact_lines == p.key_facts.split("\n")
    claims = sorted(p.claims, key=lambda c: c.id)
    assert [(c.kind, c.verified, c.source and c.source.title) for c in claims] == [
        ("texto_biblico", False, "Jonas 1:3 (informe a tradução)"),
        ("texto_biblico", False, "Jonas 1:17 (informe a tradução)"), ("opiniao", False, None)]
    notes = {s.title: s.note for s in p.sources}
    assert notes["Jonas 1:3 (informe a tradução)"] == (
        "Trecho informado pela IA, conferir: “EXEMPLO: cole aqui o trecho literal de Jonas 1:3” "
        "— afirmação: Jonas embarcou em Jope rumo a Társis")
    first, second = notes["Jonas 1:17 (informe a tradução)"].split("\n")
    assert first == "Em algumas traduções é o versículo 2:1" and second.startswith(pk.EXCERPT_LABEL)
    assert [(h.origin, h.selected) for h in sorted(p.hooks, key=lambda h: h.id)] == [("ia", True), ("ia", False)]
    [s] = p.scripts
    assert (s.status, s.origin, s.approved_at, s.approved_by, s.duration_preset) == ("rascunho", "importado", None, "", "15-30s")
    assert [sc.position for sc in s.scenes] == [0, 1, 2, 3] and s.scenes[0].camera == "Aproximação lenta"
    assert s.hashtags == ["#Jonas", "#Bíblia", "#Curiosidades"] and s.pinned_comment.startswith("Qual outra")


def test_script_hooks_come_from_the_main_block_with_the_chosen_first(client, db):
    hooks = [{"text": f"Gancho {i}", "selected": i == 11} for i in range(12)]
    p = save(db, pack("hooks", hooks))
    assert p.scripts[0].hooks == ["Gancho 11", *(f"Gancho {i}" for i in range(9))]
    assert len(p.hooks) == 12 and [h.text for h in p.hooks if h.selected] == ["Gancho 11"]


def test_same_source_keeps_the_excerpt_of_each_claim(client, db):
    p = save(db, pack("claims.1.source", "f1"))
    note = next(s.note for s in p.sources if "1:3" in s.title)
    assert note.count(pk.EXCERPT_LABEL) == 2 and len(note.split("\n")) == 2


@pytest.mark.parametrize("table", ["pautas", "sources", "claims", "hooks", "scripts", "scenes", "COMMIT", "opportunities"])
def test_failure_at_any_step_writes_nothing(app, client, db, table):
    oid = make_opp(db).id
    before, engine = snapshot(app), app.state.db.engine

    def fail(conn, cursor, statement, *_):
        if statement.upper().startswith((f"INSERT INTO {table.upper()}", f"UPDATE {table.upper()}")):
            raise RuntimeError("falha provocada")

    def fail_commit(conn):
        raise RuntimeError("falha provocada")
    hook = ("commit", fail_commit) if table == "COMMIT" else ("before_cursor_execute", fail)
    event.listen(engine, *hook)
    try:
        with pytest.raises(RuntimeError, match="falha provocada"):
            save(db, opp=oid)
    finally:
        event.remove(engine, *hook)
    db.close()
    assert snapshot(app) == before
    save(db, opp=oid)  # a trava foi liberada e nada ficou pela metade


# ---------------------------------------------------------------- duplicatas
def refused(db, data=None, opp=None, channel=BIBLE) -> pk.PackageError:
    with pytest.raises(pk.PackageError) as e:
        pk.save_package(db, pk.parse_package(dumps(data or EXAMPLE)), channel, opp, 2.5)
    return e.value


@pytest.mark.parametrize("status", ["ideia", "arquivada"])
def test_duplicate_title_with_accents_is_refused_with_a_link(app, client, db, status):
    old = Pauta(channel_id=bible(db).id, title="  É O FIM, ATENÇÃO ", status=status)
    db.add(old)
    db.commit()
    before = snapshot(app)
    e = refused(db, pack("pauta.title", "é o fim, atenção"))
    assert "Já existe uma pauta com este título" in e.problems[0]
    assert e.links == [(f"/pautas/{old.id}", f"Abrir a pauta existente (#{old.id})")] and snapshot(app) == before


def test_same_title_in_another_channel_is_not_a_duplicate(client, db):
    other = db.scalar(select(Channel).where(Channel.slug == "corinthians"))
    db.add(Pauta(channel_id=other.id, title=EXAMPLE["pauta"]["title"]))
    db.commit()
    assert save(db).id


def race(app, opp=None, titles=("Título", "Título")) -> list:
    """Dois envios que passam JUNTOS pela primeira conferência."""
    barrier, out, original = threading.Barrier(2), [], pk.check_package

    def together(db, p, *args, own_id=None, **kw):
        result = original(db, p, *args, own_id=own_id, **kw)
        if own_id is None:
            barrier.wait(timeout=10)
        return result

    def worker(title):
        with app.state.db.SessionLocal() as s:
            try:
                out.append(pk.save_package(s, pk.parse_package(dumps(pack("pauta.title", title))), BIBLE, opp, 2.5).id)
            except pk.PackageError as e:
                out.append(e.problems[0])
    pk.check_package = together
    try:
        threads = [threading.Thread(target=worker, args=(t,)) for t in titles]
        [t.start() for t in threads]
        [t.join(timeout=30) for t in threads]
    finally:
        pk.check_package = original
    assert len(out) == 2
    return sorted(out, key=str)


def test_simultaneous_submissions_create_one_pauta(app, client, db):
    ok, err = race(app, titles=("É o fim", "é O FIM"))
    assert isinstance(ok, int) and "Já existe uma pauta" in err
    assert db.scalar(select(func.count(Pauta.id))) == db.scalar(select(func.count(Script.id))) == 1


# ---------------------------------------------------------------- canal e oportunidade
def test_channel_must_match_the_screen_exist_and_be_active(app, client, db):
    before = snapshot(app)
    assert "o JSON é do canal “biblia-fe-misterios”, mas o canal escolhido na tela é “corinthians”" in refused(
        db, channel="corinthians").problems[0]
    assert "não existe ou está inativo" in refused(db, pack("channel", "outro"), channel="outro").problems[0]
    assert snapshot(app) == before
    bible(db).active = False
    db.commit()
    assert "não existe ou está inativo" in refused(db).problems[0]


def test_package_from_an_opportunity(client, db):
    o = make_opp(db)
    data = pack("pauta.priority", MISSING)
    data["pauta"]["notes"] = "Minha nota"
    p = save(db, data, opp=o.id)
    db.expire_all()
    p, o = db.get(Pauta, p.id), db.get(Opportunity, o.id)
    assert (p.opportunity_id, p.priority, o.status) == (o.id, 2, "virou_pauta")
    assert p.notes == f"Origem: oportunidade #{o.id} (ALTO_POTENCIAL, score 72).\nMinha nota"
    # gancho igual (caixa e espaços à parte) não duplica: vale o do pacote, que é o escolhido
    assert sorted((h.text, h.origin, h.selected) for h in p.hooks) == [
        ("A Bíblia não diz que foi uma baleia.", "ia", True), ("Gancho do radar", "radar", False),
        ("Que animal engoliu Jonas, segundo o texto?", "ia", False)]
    e = refused(db, pack("pauta.title", "Outro título"), opp=o.id)
    assert "já virou pauta" in e.problems[0] and e.links == [(f"/pautas/{p.id}", f"Abrir a pauta #{p.id}")]


def test_explicit_priority_wins_over_the_opportunity(client, db):
    assert save(db, pack("pauta.priority", 5), opp=make_opp(db).id).priority == 5


def test_opportunity_missing_discarded_or_from_another_channel(app, client, db):
    other = db.scalar(select(Channel).where(Channel.slug == "corinthians"))
    a, b = make_opp(db, status="descartada"), make_opp(db, channel_id=other.id)
    before = snapshot(app)
    assert "foi descartada" in refused(db, opp=a.id).problems[0]
    assert "é de outro canal" in refused(db, opp=b.id).problems[0]
    assert "não existe" in refused(db, opp=999).problems[0]
    assert snapshot(app) == before


@pytest.mark.parametrize("change,message", [("status = 'descartada'", "foi descartada"), ("channel_id = :other", "outro canal")])
def test_opportunity_is_read_again_under_the_write_lock(app, client, db, monkeypatch, change, message):
    """Outra conexão muda a oportunidade depois da primeira conferência: a sessão ainda tem o
    objeto antigo (expire_on_commit=False), mas a gravação precisa enxergar o banco."""
    o = make_opp(db)
    other = db.scalar(select(Channel.id).where(Channel.slug == "corinthians"))
    original, calls = pk.check_package, []

    def check(*args, own_id=None, **kw):
        calls.append(own_id)
        result = original(*args, own_id=own_id, **kw)
        if own_id is None:
            db.commit()  # encerra a leitura; o objeto continua carregado na sessão
            with app.state.db.engine.begin() as c:
                c.execute(text(f"UPDATE opportunities SET {change} WHERE id = :id"),
                          {"id": o.id, **({"other": other} if ":other" in change else {})})
            assert o.status == "aberta" and o.channel_id != other, "o objeto em memória está desatualizado"
        return result
    monkeypatch.setattr(pk, "check_package", check)
    assert message in refused(db, opp=o.id).problems[0]
    assert len(calls) == 2 and calls[0] is None and calls[1]
    assert db.scalar(select(func.count(Pauta.id))) == 0


def test_two_packages_cannot_use_the_same_opportunity(app, client, db):
    o = make_opp(db)
    ok, err = race(app, opp=o.id, titles=("Título A", "Título B"))
    assert isinstance(ok, int) and "já virou pauta" in err
    assert db.scalar(select(func.count(Pauta.id))) == 1


# ---------------------------------------------------------------- prompt
def test_prompt_describes_the_format_the_validator_accepts(client, db):
    for preset in PRESETS:
        prompt = pk.package_prompt(bible(db), preset, 2.5, "A fuga de Jonas")
        template = json.loads(prompt[prompt.rindex('\n{\n "version"'):])
        # campos do modelo = campos dos schemas (menos o que é opcional e explicado à parte)
        fields = {"": pk.Package, "pauta": pk.PackagePauta, "script": pk.PackageScript}
        assert set(template) == set(pk.Package.model_fields) and template["script"]["preset"] == preset
        assert set(template["pauta"]) == set(fields["pauta"].model_fields) - {"priority"}
        assert set(template["script"]) == set(fields["script"].model_fields) - {"hooks", "claims"}
        for block, model in (("sources", pk.PackageSource), ("claims", pk.PackageClaim), ("hooks", pk.PackageHook)):
            assert set(template[block][0]) == set(model.model_fields)
        assert set(template["script"]["scenes"][0]) == set(pk.PackageScene.model_fields)
        # o modelo só falha pelos "..." de preenchimento, nunca pelo nome ou tipo dos campos
        assert not [p for p in problems_or_none(template) if "desconhecido" in p or "ausente" in p or "não aceito" in p]


def problems_or_none(data) -> list[str]:
    try:
        pk.parse_package(dumps(data))
        return []
    except pk.PackageError as e:
        return e.problems


def test_prompt_demands_real_sources_and_literal_excerpts(client, db):
    o = make_opp(db, angle="A fuga", evidence=[Evidence(source="manual", url="https://ex.org/a", note="nota")])
    prompt = pk.package_prompt(bible(db), "15-30s", 2.5, "", o)
    for part in ("SOMENTE fontes que você realmente abriu", "Se não conseguir abrir uma fonte", "DIGA ISSO em texto",
                 "Nunca invente link", "trecho LITERAL", "TEMA: Jonas", "ÂNGULO: A fuga", "https://ex.org/a nota",
                 "Gancho do radar", "Citar livro, capítulo e versículo"):
        assert part in prompt
    assert "[ESCREVA O TEMA AQUI]" in pk.package_prompt(bible(db), "15-30s", 2.5)


def test_no_new_migration():
    versions = Path(__file__).parents[1] / "app" / "migrations" / "versions"
    assert sorted(f.name[:4] for f in versions.glob("0*.py")) == ["0001", "0002", "0003"]
    assert "excerpt" not in Claim.__table__.c
