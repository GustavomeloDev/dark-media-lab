"""Encerrar à força em qualquer ponto, retomar, reaproveitar e refazer."""
import signal
import subprocess
import sys

import pytest

from . import apoio
from .apoio import CENAS, executar, gravar, iniciar, itens, novo_pedido, relatorio, videos


def matar_no_ponto(pasta, etapa, contem, marca, **kw):
    p = iniciar("rodar", pasta, falso={"falhas": [{"etapa": etapa, "contem": contem, "acao": "travar", "uma_vez": str(marca)}]}, **kw)
    apoio.esperar(marca.exists)
    p.send_signal(signal.SIGKILL)
    p.wait()


# O texto faz a interrupção cair no segundo item da etapa: o primeiro já está pronto.
@pytest.mark.parametrize("etapa,contem,prontos", [("narracao", "Segunda", 1), ("conferencia", "Segunda", 3),
                                                  ("imagem", "boat", 4), ("montagem", "", 5)])
def test_kill_in_each_step_and_resume(tmp_path, etapa, contem, prontos):
    nome = gravar(tmp_path, novo_pedido())
    matar_no_ponto(tmp_path, etapa, contem, tmp_path / "marca")
    assert videos(tmp_path) == [] and not (tmp_path / "saida" / f"{nome}-relatorio.json").exists()
    antes = itens(tmp_path)
    assert len(antes) == prontos
    # o processo da etapa morre junto: a pasta fica livre em seguida
    apoio.esperar(lambda: executar("rodar", tmp_path)[0] == 0, 10)
    assert videos(tmp_path) == [f"{nome}.mp4"]
    depois = itens(tmp_path)
    assert antes.items() <= depois.items() and len(depois) == 5  # nada pronto foi refeito
    rel = relatorio(tmp_path, nome)
    assert sum(f["reaproveitada"] for f in rel["frases"]) + sum(c["reaproveitada"] for c in rel["cenas"]) == prontos
    assert not list((tmp_path / "trabalho/tmp").iterdir())


def test_kill_while_ffmpeg_is_writing(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    marca = tmp_path / "marca"
    lento = apoio.ffmpeg_de_mentira(tmp_path / "bin", f'head -c 5000 /dev/zero > "$saida"\necho $$ > {marca}.x; mv {marca}.x {marca}\n'
                                                      'exec sleep 600')
    p = iniciar("rodar", tmp_path, caminho=lento)
    apoio.esperar(marca.exists)
    p.send_signal(signal.SIGKILL)
    p.wait()
    apoio.esperar(lambda: not apoio.vivo(int(marca.read_text(encoding="utf-8"))), 5)  # o ffmpeg não fica órfão
    assert videos(tmp_path) == [] and list((tmp_path / "trabalho/tmp").iterdir())
    apoio.esperar(lambda: executar("rodar", tmp_path)[0] == 0, 10)
    assert videos(tmp_path) == [f"{nome}.mp4"] and not list((tmp_path / "trabalho/tmp").iterdir())


# A própria fila grava: relatório .txt, .json, vídeo, registro do vídeo, resumo .txt e .json.
MATAR_NA_TROCA = """
import os, signal, sys
n, momento, vezes, troca = int(sys.argv[1]), sys.argv[2], 0, os.replace
def replace(a, b):
    global vezes
    vezes += 1
    if vezes == n and momento == "antes": os.kill(os.getpid(), signal.SIGKILL)
    troca(a, b)
    if vezes == n: os.kill(os.getpid(), signal.SIGKILL)
os.replace = replace
from producao.__main__ import main
sys.exit(main(sys.argv[3:]))
"""


@pytest.mark.parametrize("momento", ["antes", "depois"])
@pytest.mark.parametrize("n", range(1, 8))
def test_kill_the_queue_at_each_file_it_publishes(tmp_path, n, momento):
    """Refazendo um vídeo que já existe, com registro da escolha: 7 gravações."""
    nome = gravar(tmp_path, novo_pedido())
    assert executar("rodar", tmp_path)[0] == 0
    video = tmp_path / "saida" / f"{nome}.mp4"
    antigo = video.read_bytes()
    pedido = str(tmp_path / "pedido-1.json")
    r = subprocess.run([sys.executable, "-c", MATAR_NA_TROCA, str(n), momento, "refazer", pedido, "--frase", "2"],
                       cwd=apoio.RAIZ, capture_output=True)
    assert r.returncode == -signal.SIGKILL
    apoio.midia_inteira(video)
    trocado = n > 4 or (n == 4 and momento == "depois")
    assert (video.read_bytes() != antigo) == trocado
    apoio.esperar(lambda: executar("rodar", tmp_path)[0] == 0, 10)
    apoio.midia_inteira(video)
    pediu = not (n == 1 and momento == "antes")  # antes da primeira gravação, o pedido de refazer não existiu
    assert relatorio(tmp_path, nome)["frases"][1]["versao"] == (2 if pediu else 1)
    assert (video.read_bytes() != antigo) == pediu


def test_there_are_exactly_seven_publications(tmp_path):
    gravar(tmp_path, novo_pedido())
    assert executar("rodar", tmp_path)[0] == 0
    r = subprocess.run([sys.executable, "-c", MATAR_NA_TROCA, "8", "antes", "refazer", str(tmp_path / "pedido-1.json"),
                        "--frase", "2"], cwd=apoio.RAIZ, capture_output=True)
    assert r.returncode == 0


# ---------------------------------------------------------------- reaproveitamento
def test_second_run_does_nothing(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    executar("rodar", tmp_path)
    arquivos = {p: p.stat().st_mtime_ns for p in (tmp_path / "saida").glob(f"{nome}*")}
    codigo, saida = executar("rodar", tmp_path, falso={"falhas": [{"etapa": e, "acao": "erro"} for e in
                                                                ("narracao", "conferencia", "imagem", "montagem")]})
    assert codigo == 0 and "já estava pronto" in saida
    assert arquivos == {p: p.stat().st_mtime_ns for p in (tmp_path / "saida").glob(f"{nome}*")}


def test_changing_a_prompt_redoes_only_that_image(tmp_path):
    velho = gravar(tmp_path, novo_pedido())
    executar("rodar", tmp_path)
    assert executar("refazer", tmp_path / "pedido-1.json", "--frase", 2)[0] == 0  # a escolha segue para o novo pedido
    antes = itens(tmp_path)
    novo = gravar(tmp_path, novo_pedido(cenas=[CENAS[0], (*CENAS[1][:2], "a big ship")]))
    assert novo != velho and executar("rodar", tmp_path)[0] == 0
    depois = itens(tmp_path)
    [unico] = depois.keys() - antes.keys()
    assert "/imagem/" in unico and antes.items() <= depois.items()
    rel = relatorio(tmp_path, novo)
    assert [c["reaproveitada"] for c in rel["cenas"]] == [True, False] and all(f["reaproveitada"] for f in rel["frases"])
    assert [f["versao"] for f in rel["frases"]] == [1, 2, 1]
    assert videos(tmp_path) == sorted([f"{velho}.mp4", f"{novo}.mp4"])  # o vídeo anterior não é apagado


def test_same_content_in_another_script_is_reused(tmp_path):
    gravar(tmp_path, novo_pedido(1))
    outro = gravar(tmp_path, novo_pedido(2))
    assert executar("rodar", tmp_path)[0] == 0 and len(itens(tmp_path)) == 5
    assert all(f["reaproveitada"] for f in relatorio(tmp_path, outro)["frases"])


def test_generator_version_and_settings_are_part_of_the_identity(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    executar("rodar", tmp_path)
    antes = itens(tmp_path)

    def com(ajuste):
        codigo = (f"import sys\nfrom producao.geradores import falso\n{ajuste}\nfrom producao.__main__ import main\n"
                  f"sys.exit(main(['rodar', {str(tmp_path)!r}]))")
        assert subprocess.run([sys.executable, "-c", codigo], cwd=apoio.RAIZ, capture_output=True).returncode == 0
        return itens(tmp_path).keys() - antes.keys()
    assert com("falso.IDENTIDADE['montagem']['versao'] = 2") == set()
    # regra nova de conferência: confere de novo, sem narrar de novo
    assert com("falso.IDENTIDADE['conferencia']['versao'] = 2") == set()
    assert {e["nome"]: e["novos"] for e in relatorio(tmp_path, nome)["etapas"]}["conferência da fala"] == 3
    novos = com("falso.IDENTIDADE['narracao']['velocidade'] = 'rapida'")
    assert len(novos) == 3 and all("/frase/" in n for n in novos)


@pytest.mark.parametrize("estrago", ["cortar", "trocar byte", "vazio", "apagar", "atalho", "registro", "registro apagado"])
@pytest.mark.parametrize("tipo", ["frase", "imagem"])
def test_damaged_item_is_redone_and_only_it(tmp_path, tipo, estrago):
    nome = gravar(tmp_path, novo_pedido())
    executar("rodar", tmp_path)
    antes = itens(tmp_path)
    alvo = sorted(k for k in antes if f"/{tipo}/" in k)[0]
    arquivo = tmp_path / alvo
    bom = arquivo.read_bytes()
    if estrago == "atalho":
        arquivo.rename(tmp_path / "fora")
        arquivo.symlink_to(tmp_path / "fora")
    elif estrago.startswith("registro"):
        registro = arquivo.with_suffix(".json")
        registro.unlink() if "apagado" in estrago else registro.write_bytes(registro.read_bytes().replace(b'"info"', b'"infO"'))
    elif estrago == "apagar":
        arquivo.unlink()
    else:
        arquivo.write_bytes({"cortar": bom[:-10], "vazio": b"", "trocar byte": bom[:60] + bytes([bom[60] ^ 1]) + bom[61:]}[estrago])
    (tmp_path / "saida" / f"{nome}.mp4").unlink()
    assert executar("rodar", tmp_path)[0] == 0
    depois = itens(tmp_path)
    assert {k for k in antes if depois[k] != antes[k]} == {alvo}
    assert arquivo.read_bytes() == bom and not arquivo.is_symlink()


@pytest.mark.parametrize("estrago", ["cortado", "apagado", "relatorio"])
def test_damaged_output_is_rebuilt_without_generating_again(tmp_path, estrago):
    nome = gravar(tmp_path, novo_pedido())
    executar("rodar", tmp_path)
    antes, video = itens(tmp_path), tmp_path / "saida" / f"{nome}.mp4"
    if estrago == "relatorio":
        (tmp_path / "saida" / f"{nome}-relatorio.txt").write_text("pela metade", encoding="utf-8")
    elif estrago == "cortado":
        video.write_bytes(video.read_bytes()[:-100])
    else:
        video.unlink()
    assert executar("rodar", tmp_path)[0] == 0
    apoio.midia_inteira(video)
    assert itens(tmp_path) == antes and relatorio(tmp_path, nome)["situacao"] == "pronto"


# ---------------------------------------------------------------- refazer
REPETIDAS = [("Fim. Meio. Fim.", "", "same sea"), ("Fim.", "", "same sea")]


def versoes(pasta, nome):
    rel = relatorio(pasta, nome)
    return [f["versao"] for f in rel["frases"]], [c["versao"] for c in rel["cenas"]]


def test_redo_changes_only_the_chosen_item_even_when_repeated(tmp_path):
    nome = gravar(tmp_path, novo_pedido(cenas=REPETIDAS))
    executar("rodar", tmp_path)
    assert len(itens(tmp_path)) == 3  # “Fim.”, “Meio.” e uma imagem
    pedido = tmp_path / "pedido-1.json"

    def refazer(*args):
        antes = itens(tmp_path)
        assert executar("refazer", pedido, *args)[0] == 0
        depois = itens(tmp_path)
        assert antes.items() <= depois.items() and len(depois) == len(antes) + 1  # uma geração nova, e só uma
        return versoes(tmp_path, nome)
    assert refazer("--frase", 3) == ([1, 1, 2, 1], [1, 1])
    assert refazer("--frase", 1) == ([3, 1, 2, 1], [1, 1])  # não repete a versão que já toca na frase 3
    assert refazer("--frase", 3) == ([3, 1, 4, 1], [1, 1])
    assert refazer("--cena", 2) == ([3, 1, 4, 1], [1, 2])
    video = (tmp_path / "saida" / f"{nome}.mp4").read_bytes()
    antes = itens(tmp_path)
    assert executar("rodar", tmp_path)[0] == 0 and itens(tmp_path) == antes
    (tmp_path / "saida" / f"{nome}.mp4").unlink()
    assert executar("rodar", tmp_path)[0] == 0  # mesmo remontando, a escolha vale
    assert versoes(tmp_path, nome) == ([3, 1, 4, 1], [1, 2]) and itens(tmp_path) == antes
    assert (tmp_path / "saida" / f"{nome}.mp4").read_bytes() == video


def test_interrupted_redo_is_finished_by_the_next_run(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    executar("rodar", tmp_path)
    codigo, saida = executar("refazer", tmp_path / "pedido-1.json", "--cena", 1,
                             falso={"falhas": [{"etapa": "imagem", "acao": "erro"}]})
    assert codigo == 1 and videos(tmp_path) == [f"{nome}.mp4"]
    assert "execução anterior" in (tmp_path / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8")
    assert executar("rodar", tmp_path)[0] == 0 and versoes(tmp_path, nome) == ([1, 1, 1], [2, 1])


@pytest.mark.parametrize("args,mensagem", [(("--frase", 0), "frases de 1 a 3"), (("--frase", 4), "frases de 1 a 3"),
                                           (("--cena", 3), "cenas de 1 a 2"), (("--cena", 2), "não tem prompt")])
def test_redo_of_something_that_does_not_exist(tmp_path, args, mensagem):
    gravar(tmp_path, novo_pedido(cenas=[CENAS[0], ("Terceira.", "", "")]))
    codigo, saida = executar("refazer", tmp_path / "pedido-1.json", *args)
    assert codigo == 1 and mensagem in saida and not (tmp_path / "trabalho/escolhas").exists()


def test_damaged_choices_are_reported_instead_of_forgotten(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    executar("refazer", tmp_path / "pedido-1.json", "--frase", 1)
    registro = tmp_path / "trabalho/escolhas/roteiro-1.json"
    registro.write_bytes(registro.read_bytes()[:-5])
    assert executar("rodar", tmp_path)[0] == 1
    assert "itens refeitos está danificado" in relatorio(tmp_path, nome)["erro"]
