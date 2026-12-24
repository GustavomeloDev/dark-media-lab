import copy
import json
import os
import re
from pathlib import Path

import pytest

from producao import pedido as pd

from .apoio import executar, novo_pedido, selar

DOCS = Path(__file__).resolve().parents[2] / "docs"


def ler(obj, **kw):
    return pd.interpretar(json.dumps(obj, ensure_ascii=False, **kw).encode("utf-8"))


def test_documented_example_is_accepted_and_the_code_matches_the_contract():
    bruto = (DOCS / "exemplo_pedido.json").read_bytes()
    p = pd.interpretar(bruto)
    assert (p.id, len(p.cenas), p.nome) == (12, 2, "pedido-12-8c916892")
    assert p.cenas[0].texto_na_tela == "Não era baleia?\nO que o texto de Jonas diz"
    codigo = re.search(r"```python\n(.*?)```", (DOCS / "PEDIDO_PRODUCAO.md").read_text(encoding="utf-8"), re.DOTALL)[1]
    escopo = {}
    exec(codigo, escopo)
    especial = novo_pedido(titulo='Ação “x” \\ "y" 🐟 \u2028 / \x07')
    assert escopo["integridade"](especial) == pd.integridade(especial) == ler(especial).integridade


def mudar(caminho: str, valor, apagar=False):
    p = copy.deepcopy(novo_pedido())
    *pais, ultimo = [int(x) if x.isdigit() else x for x in caminho.split(".")]
    alvo = p
    for x in pais:
        alvo = alvo[x]
    if apagar:
        del alvo[ultimo]
    else:
        alvo[ultimo] = valor
    return selar(p) if caminho != "integridade" else p


@pytest.mark.parametrize("caminho,valor,mensagem", [
    ("tipo", "outro", "não é um pedido"), ("versao", 2, "versão desconhecida"), ("versao", 0, "versão desconhecida"),
    ("versao", True, "versão desconhecida"), ("versao", 1.0, "versão desconhecida"), ("versao", "1", "versão desconhecida"),
    ("extra", 1, "campo desconhecido: 'extra'"), ("roteiro.extra", 1, "roteiro: campo desconhecido"),
    ("cenas.1.extra", None, "cena 2: campo desconhecido"),
    ("roteiro", [], "roteiro deveria ser objeto"), ("cenas", {}, "cenas deveria ser lista"), ("cenas", [], "não tem cenas"),
    ("cenas.0", "x", "cena 1: deveria ser um objeto"), ("roteiro.id", "1", "id deveria ser número inteiro"),
    ("roteiro.id", True, "id deveria ser número inteiro"), ("roteiro.id", 1.0, "id deveria ser número inteiro"),
    ("roteiro.id", 0, "id fora do intervalo"), ("roteiro.id", 2**63, "id fora do intervalo"),
    ("roteiro.titulo", None, "titulo deveria ser texto"), ("roteiro.titulo", " ", "titulo vazio"),
    ("roteiro.aprovado_em", 5, "aprovado_em deveria ser texto ou null"),
    ("roteiro.aprovado_em", "2026-12-24", "aprovado_em deveria estar"),
    ("roteiro.aprovado_em", "2026-02-30T00:00:00Z", "aprovado_em deveria estar"),
    ("roteiro.aprovado_em", "2026-1-2T3:4:5Z", "aprovado_em deveria estar"),
    ("cenas.1.ordem", 3, "ordem deveria ser 2"), ("cenas.0.ordem", True, "ordem deveria ser número"),
    ("cenas.0.narracao", None, "narracao deveria ser texto"), ("cenas.0.narracao", "", "não tem texto para falar"),
    ("cenas.0.narracao", "... 👇", "não tem texto para falar"), ("cenas.0.texto_na_tela", "a\r\nb", "quebra de linha"),
    ("cenas.0.prompt_imagem", 3, "prompt_imagem deveria ser texto"),
    ("integridade", "sha256:" + "0" * 64, "integridade não confere"), ("integridade", 1, "integridade deveria ser texto"),
])
def test_refused(caminho, valor, mensagem):
    with pytest.raises(pd.PedidoInvalido, match=re.escape(mensagem)):
        ler(mudar(caminho, valor))


@pytest.mark.parametrize("campo", ["tipo", "versao", "roteiro", "cenas", "integridade", "roteiro.id", "roteiro.titulo",
                                   "roteiro.aprovado_em", "cenas.0.ordem", "cenas.1.narracao", "cenas.0.texto_na_tela",
                                   "cenas.0.prompt_imagem"])
def test_missing_field_is_refused(campo):
    p = mudar(campo, None, apagar=True) if campo != "integridade" else {
        k: v for k, v in novo_pedido().items() if k != "integridade"}
    with pytest.raises(pd.PedidoInvalido):
        ler(p)


def test_text_changed_after_download_is_refused():
    p = novo_pedido()
    p["cenas"][0]["narracao"] += " "
    with pytest.raises(pd.PedidoInvalido, match="alterado"):
        ler(p)
    assert ler(novo_pedido(), indent=3).id == 1  # espaços do arquivo não contam


@pytest.mark.parametrize("dados,mensagem", [
    (b"", "JSON"), (b"{", "JSON"), (b"[" * 200_000, "JSON"), (b"[]", "não é um pedido"), (b"null", "não é um pedido"),
    (b"\xff\xfe{}", "UTF-8"), (b'{"tipo":"a","tipo":"b"}', "campo repetido: 'tipo'"),
    (b'{"a":{"b":1,"b":1}}', "campo repetido: 'b'"), (b'{"tipo":NaN}', "valor não permitido"),
    (b'{"tipo":' + b"9" * 5000 + b"}", "JSON"), (b"\xef\xbb\xbf{}", "BOM"),
])
def test_broken_files_are_refused(dados, mensagem):
    with pytest.raises(pd.PedidoInvalido, match=mensagem):
        pd.interpretar(dados)


def test_lone_surrogate_is_refused():
    bruto = json.dumps(novo_pedido()).replace("T\\u00edtulo de teste", "\\ud800")
    assert "\\ud800" in bruto
    with pytest.raises(pd.PedidoInvalido, match="caracteres inválidos"):
        pd.interpretar(bruto.encode())


def test_size_limit_is_exact(tmp_path):
    bruto = json.dumps(novo_pedido()).encode()
    f = tmp_path / "p.json"
    f.write_bytes(bruto + b" " * (256 * 1024 - len(bruto)))
    assert pd.ler_pedido(f).id == 1
    f.write_bytes(bruto + b" " * (256 * 1024 - len(bruto) + 1))
    with pytest.raises(pd.PedidoInvalido, match="256 KB"):
        pd.ler_pedido(f)


def test_shortcuts_and_special_files_are_refused(tmp_path):
    real = tmp_path / "real.txt"
    real.write_text(json.dumps(novo_pedido()), encoding="utf-8")
    (tmp_path / "a.json").symlink_to(real)
    (tmp_path / "b.json - Atalho.lnk").write_bytes(b"L")
    (tmp_path / "c.json").mkdir()
    os.mkfifo(tmp_path / "d.json")
    (tmp_path / ".oculto.json").write_text("{", encoding="utf-8")
    assert [p.name for p in pd.listar(tmp_path)] == ["a.json", "b.json - Atalho.lnk", "c.json", "d.json"]
    for p, mensagem in zip(pd.listar(tmp_path), ("atalho", "atalho", "não foi possível ler|comum", "comum")):
        with pytest.raises(pd.PedidoInvalido, match=mensagem):
            pd.ler_pedido(p)


def test_texts_above_the_recommended_limits_are_accepted_with_warnings():
    p = ler(novo_pedido(cenas=[("N\x07.", "a" * 200 + "\n" + "b" * 200 + "\nc", "very " * 300), ("N.", "", " ")]))
    assert len(p.cenas[0].texto_na_tela) == 403
    assert [a.split(": ", 1)[1][:22] for a in pd.avisos(p)] == [
        "título na tela com 200", "detalhe na tela com 20", "texto na tela com 3 li", "prompt de imagem com 3",
        "há caracteres de contr", "sem prompt de imagem; "]


def test_natural_order(tmp_path):
    for n in ("pedido-10.json", "pedido-2.json", "pedido-2 (1).json", "Pedido-1.JSON", "leia.txt"):
        (tmp_path / n).touch()
    assert [p.name for p in pd.listar(tmp_path)] == ["Pedido-1.JSON", "pedido-2 (1).json", "pedido-2.json", "pedido-10.json"]


def test_validar_command_reads_only(tmp_path):
    (tmp_path / "bom.json").write_text(json.dumps(novo_pedido()), encoding="utf-8")
    assert executar("validar", tmp_path)[0] == 0
    (tmp_path / "ruim.json").write_text("{", encoding="utf-8")
    codigo, saida = executar("validar", tmp_path)
    assert codigo == 1 and "VÁLIDO    bom.json" in saida and "INVÁLIDO  ruim.json" in saida
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bom.json", "ruim.json"]
    vazia = tmp_path / "vazia"
    vazia.mkdir()
    assert executar("validar", vazia)[0] == 2
