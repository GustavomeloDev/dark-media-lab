"""Mais de um pedido do mesmo roteiro na pasta, e o comando de refazer escrito no relatório."""
import json
import os
import subprocess
import sys

import pytest

from producao.atual import comparar
from producao.pedido import interpretar
from producao.relatorio import comando_refazer

from . import apoio
from .apoio import CENAS, executar, gravar, itens, novo_pedido, relatorio, selar, videos

DIA = "2026-12-{:02}T10:00:00Z"
VELHO, NOVO = DIA.format(1), DIA.format(2)


def pedido(quando, prompt="a calm sea", id=1):
    p = novo_pedido(id, [(CENAS[0][0], "", prompt)])
    p["roteiro"]["aprovado_em"] = quando
    return selar(p)


def resumo(pasta) -> dict[str, dict]:
    linhas = json.loads((pasta / "saida/resumo.json").read_text(encoding="utf-8"))["pedidos"]
    return {x["arquivo"]: x for x in linhas}


# ---------------------------------------------------------------- qual vale
@pytest.mark.parametrize("datas,substituidos,conflitos", [
    ([VELHO], {}, set()), ([VELHO, NOVO], {0: "1.json"}, set()), ([NOVO, VELHO], {1: "0.json"}, set()),
    ([VELHO, VELHO], {}, {0, 1}), ([None, NOVO], {}, {0, 1}), ([None, None], {}, {0, 1}),
    ([DIA.format(9), DIA.format(10), VELHO], {0: "1.json", 2: "1.json"}, set()),
    ([VELHO, VELHO, NOVO], {0: "2.json", 1: "2.json"}, set()),
    ([VELHO, NOVO, NOVO], {0: "1.json e 2.json"}, {1, 2}),
    ([VELHO, NOVO, None], {}, {0, 1, 2}),
])
def test_only_the_approval_date_decides(datas, substituidos, conflitos):
    ps = [interpretar(json.dumps(pedido(d, f"p{i}")).encode(), f"{i}.json") for i, d in enumerate(datas)]
    outro = interpretar(json.dumps(pedido(DIA.format(30), id=2)).encode(), "outro.json")
    copia = [interpretar(json.dumps(pedido(d, f"p{i}")).encode(), "copia.json") for i, d in enumerate(datas)]
    achados = comparar([*ps, outro, *copia])  # outro roteiro e cópias não contam
    assert achados[0] == {ps[i].integridade: por for i, por in substituidos.items()}
    assert set(achados[1]) == {ps[i].integridade for i in conflitos}


def test_only_the_newest_order_is_produced(tmp_path):
    velho = gravar(tmp_path, pedido(VELHO), "pedido-1 (2).json")
    novo = gravar(tmp_path, pedido(NOVO, "a big ship"), "pedido-1.json")
    codigo, saida = executar("rodar", tmp_path)
    assert codigo == 0 and videos(tmp_path) == [f"{novo}.mp4"], saida
    linha = resumo(tmp_path)["pedido-1 (2).json"]
    assert linha == {"arquivo": "pedido-1 (2).json", "situacao": "substituido", "video": None,
                     "detalhe": "há um pedido mais novo deste roteiro: pedido-1.json"}
    assert "SUBSTITUÍDO: há um pedido mais novo" in (tmp_path / "saida/resumo.txt").read_text(encoding="utf-8")
    assert not list((tmp_path / "saida").glob(f"{velho}*")) and len(itens(tmp_path)) == 3


@pytest.mark.parametrize("falso,sufixo,codigo", [(None, "", 0), ({"reprovar": ["Segunda"]}, "-REVISAR", 3)])
def test_video_of_the_replaced_order_stays_with_a_warning(tmp_path, falso, sufixo, codigo):
    velho = gravar(tmp_path, pedido(VELHO), "pedido-1.json")
    assert executar("rodar", tmp_path, falso=falso)[0] == codigo
    antes = {p.name: p.read_bytes() for p in (tmp_path / "saida").glob(f"{velho}*")}
    novo = novo_pedido(1, [("Tudo novo.", "", "")])
    novo["roteiro"]["aprovado_em"] = NOVO
    nome = gravar(tmp_path, selar(novo), "pedido-1 (1).json")
    assert executar("rodar", tmp_path)[0] == 0  # nem a pendência do antigo muda o código
    assert videos(tmp_path) == sorted([f"{velho}{sufixo}.mp4", f"{nome}.mp4"])
    assert antes == {p.name: p.read_bytes() for p in (tmp_path / "saida").glob(f"{velho}*")}
    linha = resumo(tmp_path)["pedido-1.json"]
    assert linha["situacao"] == "substituido" and "pedido-1 (1).json" in linha["detalhe"]
    assert f"o vídeo {velho}{sufixo}.mp4, que está na pasta, ficou desatualizado" in linha["detalhe"]


def test_redo_of_a_replaced_order_is_refused(tmp_path):
    gravar(tmp_path, pedido(VELHO), "pedido-1.json")
    novo = gravar(tmp_path, pedido(NOVO, "a big ship"), "pedido-1 (1).json")
    codigo, saida = executar("refazer", tmp_path / "pedido-1.json", "--frase", 1)
    assert codigo == 1 and "substituído" in saida and "pedido-1 (1).json" in saida
    assert not (tmp_path / "trabalho/escolhas").exists() and videos(tmp_path) == []
    assert executar("refazer", tmp_path / "pedido-1 (1).json", "--frase", 1)[0] == 0 and videos(tmp_path) == [f"{novo}.mp4"]


def test_replaced_order_does_not_hide_a_failure_and_invalid_order_replaces_nothing(tmp_path):
    velho = gravar(tmp_path, pedido(VELHO), "a.json")
    ruim = pedido(NOVO, "bad")
    gravar(tmp_path, {**ruim, "integridade": "sha256:" + "0" * 64}, "b.json")
    assert executar("rodar", tmp_path)[0] == 1 and videos(tmp_path) == [f"{velho}.mp4"]
    gravar(tmp_path, ruim, "b.json")
    assert executar("rodar", tmp_path, falso={"falhas": [{"etapa": "imagem", "contem": "bad", "acao": "erro"}]})[0] == 1
    assert [x["situacao"] for x in resumo(tmp_path).values()] == ["substituido", "falha"]


@pytest.mark.parametrize("datas", [(NOVO, NOVO), (NOVO, None), (None, None)])
def test_without_a_newest_both_are_produced_with_a_warning(tmp_path, datas):
    nomes = [gravar(tmp_path, pedido(d, f"sea {i}"), f"p{i}.json") for i, d in enumerate(datas)]
    assert executar("rodar", tmp_path)[0] == 0 and videos(tmp_path) == sorted(f"{n}.mp4" for n in nomes)
    for i, nome in enumerate(nomes):
        aviso = f"Há mais de um pedido deste roteiro na pasta, e a data de aprovação não mostra qual é o atual (outro: p{1 - i}.json)"
        assert aviso in (tmp_path / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8")
        assert relatorio(tmp_path, nome)["avisos"][0].startswith(aviso)
        assert resumo(tmp_path)[f"p{i}.json"]["situacao"] == "pronto" and aviso in resumo(tmp_path)[f"p{i}.json"]["detalhe"]
    assert executar("refazer", tmp_path / "p0.json", "--cena", 1)[0] == 0  # sem saber qual é o novo, não recusa
    assert "outro: p1.json" in resumo(tmp_path)["p0.json"]["detalhe"]


def test_warning_follows_the_folder_without_redoing_the_video(tmp_path):
    a = gravar(tmp_path, pedido(None), "a.json")
    executar("rodar", tmp_path)
    video = tmp_path / "saida" / f"{a}.mp4"
    antes = video.stat().st_mtime_ns

    def avisado():
        assert executar("rodar", tmp_path)[0] == 0 and video.stat().st_mtime_ns == antes
        return [x for x in relatorio(tmp_path, a)["avisos"] if "mais de um pedido" in x]
    assert avisado() == []
    gravar(tmp_path, pedido(NOVO, "a big ship"), "b.json")
    assert len(avisado()) == 1 and len(avisado()) == 1
    (tmp_path / "b.json").unlink()
    assert avisado() == []


# ---------------------------------------------------------------- comando do relatório
ESTRANHOS = [b"pedido-3 (1).json", "it's $HOME `id` \"ação\" & ; * ✓.json".encode(), b"-n.json", b"duas\nlinhas' \\.json", b"\xff\xfe.json"]


def argumentos(comando: str) -> list[bytes]:
    r = subprocess.run(["bash", "-c", f'python() {{ printf "%s\\0" "$@"; }}\n{comando}'.encode()], capture_output=True, cwd=apoio.RAIZ)
    assert r.returncode == 0 and not r.stderr
    return r.stdout.split(b"\0")[:-1]


@pytest.mark.parametrize("nome", ESTRANHOS)
@pytest.mark.parametrize("pasta", [apoio.RAIZ, apoio.RAIZ / "producao/pedidos", apoio.RAIZ.parent / "outra pasta"])
def test_command_points_to_the_exact_file(pasta, nome):
    caminho = pasta / os.fsdecode(nome)
    comando = comando_refazer(caminho)
    assert "\n" not in comando
    modulo, programa, verbo, alvo = argumentos(comando)
    assert (modulo, programa, verbo) == (b"-m", b"producao", b"refazer") and not alvo.startswith(b"-")
    assert os.path.normpath(os.path.join(os.fsencode(apoio.RAIZ), alvo)) == os.fsencode(caminho)


def test_command_is_relative_inside_the_repository():
    assert comando_refazer(apoio.RAIZ / "producao/pedidos/pedido-3.json") == "python -m producao refazer producao/pedidos/pedido-3.json"
    assert comando_refazer(apoio.RAIZ / "producao/pedidos/pedido-3 (1).json") == \
        "python -m producao refazer 'producao/pedidos/pedido-3 (1).json'"


def colar(pasta, nome) -> tuple[int, str]:
    """Copia o comando do relatório em texto e executa na raiz do repositório."""
    linhas = (pasta / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8").splitlines()
    comando = linhas[linhas.index("    para refazer, na raiz do repositório:") + 1]
    bin_ = pasta.parent / "bin"
    bin_.mkdir(exist_ok=True)
    (bin_ / "python").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    (bin_ / "python").chmod(0o755)
    r = subprocess.run(["bash", "-c", comando.encode()], cwd=apoio.RAIZ, env=apoio._ambiente(None, bin_), capture_output=True)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8")


@pytest.mark.parametrize("arquivo", ESTRANHOS)
def test_command_in_the_report_works_when_pasted(tmp_path, arquivo):
    pasta = tmp_path / "minha fila"
    nome = gravar(pasta, novo_pedido(3), os.fsdecode(arquivo))
    assert executar("rodar", pasta, falso={"reprovar": ["Segunda"]})[0] == 3
    codigo, saida = colar(pasta, nome)
    assert codigo == 0 and "frase 2, versão 2" in saida, saida
    assert videos(pasta) == [f"{nome}.mp4"] and [f["versao"] for f in relatorio(pasta, nome)["frases"]] == [1, 2, 1]


def test_command_follows_a_renamed_file_or_folder(tmp_path):
    pasta = tmp_path / "antes"
    nome = gravar(pasta, novo_pedido(3))
    assert executar("rodar", pasta, falso={"reprovar": ["Segunda"]})[0] == 3
    (pasta / "pedido-3.json").rename(pasta / "pedido-3 (1).json")
    pasta = pasta.rename(tmp_path / "depois")
    assert executar("rodar", pasta)[0] == 3
    assert relatorio(pasta, nome)["pedido"]["arquivo"] == "pedido-3 (1).json"
    assert colar(pasta, nome)[0] == 0
