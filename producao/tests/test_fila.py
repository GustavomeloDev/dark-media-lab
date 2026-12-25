"""Fila, falhas isoladas, trava e publicação."""
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

import pytest

from producao import midia
from producao.arquivos import FilaOcupada, Pasta
from producao.processos import FalhaEtapa
from producao.processos import executar as executar_etapa

from . import apoio
from .apoio import executar, ffmpeg_de_mentira, gravar, iniciar, novo_pedido, relatorio, videos

FFMPEG = shutil.which("ffmpeg")


def test_order_becomes_a_checked_mp4_with_report(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    codigo, saida = executar("rodar", tmp_path)
    assert codigo == 0, saida
    assert sorted(p.name for p in (tmp_path / "saida").iterdir()) == sorted([
        ".gitignore", f"{nome}.mp4", f"{nome}-relatorio.txt", f"{nome}-relatorio.json", "resumo.txt", "resumo.json"])
    info = midia.sondar(tmp_path / "saida" / f"{nome}.mp4")  # ffprobe
    video, audio = sorted(info["streams"], key=lambda s: s["codec_type"], reverse=True)
    assert (video["codec_name"], video["width"], video["height"], video["r_frame_rate"]) == ("h264", 1080, 1920, "30/1")
    rel = relatorio(tmp_path, nome)
    dur = rel["video"]["duracao_s"]
    assert audio["codec_name"] == "aac" and abs(float(audio["duration"]) - dur) < 0.1
    assert abs(float(info["format"]["duration"]) - dur) < 0.1 and 1 < dur < 5
    assert rel["situacao"] == "pronto" and rel["pendencias"] == []
    assert [f["texto"] for f in rel["frases"]] == ["Primeira frase.", "Segunda frase?", "Terceira frase."]
    assert [f["cena"] for f in rel["frases"]] == [1, 1, 2] and all(f["tentativas"] == 1 for f in rel["frases"])
    assert all(a["inicio_s"] < a["fim_s"] < b["inicio_s"] for a, b in zip(rel["frases"], rel["frases"][1:]))
    assert rel["cenas"][1]["inicio_s"] == pytest.approx(rel["frases"][2]["inicio_s"], abs=0.04)
    assert [e["nome"] for e in rel["etapas"]] == ["narração", "conferência da fala", "imagens", "montagem"]
    assert "GERADOR FALSO" in rel["avisos"][0] and str(tmp_path) not in json.dumps(rel)
    assert not list((tmp_path / "trabalho" / "tmp").iterdir())


def test_rejected_sentence_gets_four_tries_and_the_revisar_name(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    codigo, saida = executar("rodar", tmp_path, falso={"reprovar": ["Segunda"]})
    assert codigo == 3 and videos(tmp_path) == [f"{nome}-REVISAR.mp4"], saida
    rel = relatorio(tmp_path, nome)
    assert [f["tentativas"] for f in rel["frases"]] == [1, 4, 1]
    [p] = rel["pendencias"]
    assert (p["frase"], p["texto"], p["ouvido"]) == (2, "Segunda frase?", "(simulado) outra coisa")
    assert (p["inicio_s"], p["fim_s"]) == (rel["frases"][1]["inicio_s"], rel["frases"][1]["fim_s"])
    texto = (tmp_path / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8")
    assert texto.startswith("REVISAR: ") and "--frase 2" in texto and "Segunda frase?" in texto
    # rodar de novo não apaga a pendência; refazer com sucesso tira o -REVISAR
    assert executar("rodar", tmp_path)[0] == 3
    assert executar("refazer", tmp_path / "pedido-1.json", "--frase", 2)[0] == 0
    assert videos(tmp_path) == [f"{nome}.mp4"]
    assert json.loads((tmp_path / "saida/resumo.json").read_text(encoding="utf-8"))["pedidos"][0]["situacao"] == "pronto"


def test_good_invalid_and_failing_orders_in_the_same_queue(tmp_path):
    bom1 = gravar(tmp_path, novo_pedido(1))
    gravar(tmp_path, {**novo_pedido(2), "versao": 9})
    falha = gravar(tmp_path, novo_pedido(3, [("Ruim.", "", "bad image")]))
    (tmp_path / "pedido-4.json").symlink_to(tmp_path / "pedido-1.json")
    bom2 = gravar(tmp_path, novo_pedido(5, [("Outra.", "", "")]))
    gravar(tmp_path, novo_pedido(1), "pedido-6.json")
    codigo, saida = executar("rodar", tmp_path, falso={"falhas": [{"etapa": "imagem", "contem": "bad", "acao": "erro"}]})
    assert codigo == 1 and videos(tmp_path) == [f"{bom1}.mp4", f"{bom2}.mp4"], saida
    resumo = json.loads((tmp_path / "saida/resumo.json").read_text(encoding="utf-8"))["pedidos"]
    assert [x["situacao"] for x in resumo] == ["pronto", "invalido", "falha", "invalido", "pronto", "repetido"]
    rel = relatorio(tmp_path, falha)
    assert rel["situacao"] == "falha" and "falha simulada" in rel["erro"] and rel["video"] is None
    assert "FALHA: " in (tmp_path / "saida" / f"{falha}-relatorio.txt").read_text(encoding="utf-8")
    # causa resolvida: só o que faltava é feito
    antes = apoio.itens(tmp_path)
    assert executar("rodar", tmp_path)[0] == 1 and f"{falha}.mp4" in videos(tmp_path)  # os inválidos continuam
    depois = apoio.itens(tmp_path)
    assert {k: depois[k] for k in antes} == antes and len(depois) == len(antes) + 1


@pytest.mark.parametrize("acao,mensagem", [("morrer", "falta de memória"), ("memoria", "faltou memória"),
                                           ("travar", "tempo máximo"), ("disco", "disco está cheio")])
@pytest.mark.parametrize("etapa", ["narracao", "conferencia", "imagem", "montagem"])
def test_no_failure_stops_the_other_orders(tmp_path, etapa, acao, mensagem):
    ruim = gravar(tmp_path, novo_pedido(1, [("Ruim.", "", "Ruim")]))
    bom = gravar(tmp_path, novo_pedido(2))
    falso = {"falhas": [{"etapa": etapa, "contem": "Ruim", "acao": acao}]}
    if acao == "travar":
        falso["limites"] = {etapa: 3}
    codigo, saida = executar("rodar", tmp_path, falso=falso)
    assert codigo == 1 and videos(tmp_path) == [f"{bom}.mp4"], saida
    assert mensagem in relatorio(tmp_path, ruim)["erro"]
    assert not list((tmp_path / "trabalho/tmp").iterdir())


@pytest.mark.parametrize("etapa", ["narracao", "conferencia", "imagem", "montagem"])
def test_one_crash_is_retried_and_reported(tmp_path, etapa):
    nome = gravar(tmp_path, novo_pedido())
    falso = {"falhas": [{"etapa": etapa, "acao": "morrer", "uma_vez": str(tmp_path / "marca")}]}
    assert executar("rodar", tmp_path, falso=falso)[0] == 0
    [e] = [e for e in relatorio(tmp_path, nome)["etapas"] if e["falhas"]]
    assert e["processos"] == 2 and "falta de memória" in e["falhas"][0]


def test_strange_file_names_do_not_stop_the_queue(tmp_path):
    bruto = json.dumps(novo_pedido()).encode()
    for nome, dados in ((b"a\xff.json", bruto), (b"b\xfe.json", b"{"), ("ação ✓.json".encode(), bruto)):
        with open(os.path.join(os.fsencode(tmp_path), nome), "wb") as f:
            f.write(dados)
    assert executar("rodar", tmp_path)[0] == 1 and len(videos(tmp_path)) == 1
    resumo = json.loads((tmp_path / "saida/resumo.json").read_text(encoding="utf-8"))["pedidos"]
    assert [(x["arquivo"], x["situacao"]) for x in resumo] == [("ação ✓.json", "pronto"), ("a\ufffd.json", "repetido"),
                                                              ("b\ufffd.json", "invalido")]


def test_narration_near_the_size_limit_does_not_hold_the_queue(tmp_path):
    for id, enchimento in ((1, " "), (2, ".")):
        gravar(tmp_path, novo_pedido(id, [("a" + enchimento * 260_000 + " Fim.", "", "")]))
        assert 255_000 < (tmp_path / f"pedido-{id}.json").stat().st_size <= 256 * 1024
    inicio = time.monotonic()
    codigo, saida = executar("rodar", tmp_path)
    assert codigo == 0 and len(videos(tmp_path)) == 2, saida
    assert time.monotonic() - inicio < 30


# ---------------------------------------------------------------- entrega
def test_each_video_is_available_before_the_queue_ends(tmp_path):
    bom = gravar(tmp_path, novo_pedido(1))
    gravar(tmp_path, novo_pedido(2, [("Demora.", "", "")]))
    marca = tmp_path / "marca"
    p = iniciar("rodar", tmp_path, falso={"falhas": [{"etapa": "narracao", "contem": "Demora", "acao": "travar",
                                                     "uma_vez": str(marca)}]})
    try:
        apoio.esperar(marca.exists)
        assert videos(tmp_path) == [f"{bom}.mp4"] and relatorio(tmp_path, bom)["situacao"] == "pronto"
        assert "PRONTO" in (tmp_path / "saida/resumo.txt").read_text(encoding="utf-8")
    finally:
        p.send_signal(signal.SIGTERM)
        assert p.wait(10) == 130


@pytest.mark.parametrize("estrago", ['truncate -s $(($(stat -c %s "$saida") * 6 / 10)) "$saida"', ': > "$saida"',
                                     f'{FFMPEG} -y -v error -i "$saida" -c copy -t 1 -f mp4 "$saida.x" && mv "$saida.x" "$saida"',
                                     f'{FFMPEG} -y -v error -i "$saida" -c copy -an -f mp4 "$saida.x" && mv "$saida.x" "$saida"'])
def test_partial_or_wrong_mp4_is_never_published(tmp_path, estrago):
    """O ffmpeg termina “bem”, mas o arquivo sai cortado, vazio, curto ou sem som."""
    nome = gravar(tmp_path, novo_pedido())
    corta = ffmpeg_de_mentira(tmp_path / "bin", f'{FFMPEG} "$@" && {estrago}')
    codigo, _ = executar("rodar", tmp_path, caminho=corta)
    erro = relatorio(tmp_path, nome)["erro"]
    assert codigo == 1 and videos(tmp_path) == []
    assert "ffprobe falhou" in erro or "o MP4 saiu diferente" in erro


def test_generator_that_delivers_an_empty_file_is_a_failure():
    for dados in (b"", b"RIFF", b"\x89PNG\r\n\x1a\n"):
        with pytest.raises(midia.MidiaInvalida):
            midia.conferir_wav(dados)
        with pytest.raises(midia.MidiaInvalida):
            midia.conferir_png(dados)


# ---------------------------------------------------------------- disco cheio
def test_full_disk_during_ffmpeg(tmp_path):
    nome = gravar(tmp_path, novo_pedido())
    cheio = ffmpeg_de_mentira(tmp_path / "bin", 'head -c 5000 /dev/zero > "$saida"\necho "x: No space left on device" >&2; exit 1')
    assert executar("rodar", tmp_path, caminho=cheio)[0] == 1
    assert "disco está cheio" in relatorio(tmp_path, nome)["erro"] and videos(tmp_path) == []
    assert not list((tmp_path / "trabalho/tmp").iterdir())
    assert executar("rodar", tmp_path)[0] == 0 and videos(tmp_path) == [f"{nome}.mp4"]


@contextmanager
def disco_pequeno(ponto: Path, tamanho: str):
    ponto.mkdir()
    if subprocess.run(["mount", "-t", "tmpfs", "-o", f"size={tamanho}", "tmpfs", ponto], capture_output=True).returncode:
        pytest.skip("precisa de permissão para montar um disco de teste")
    try:
        yield ponto
    finally:
        subprocess.run(["umount", "-l", ponto], check=True)


def test_really_full_disk_and_recovery(tmp_path):
    with disco_pequeno(tmp_path / "disco", "600k") as d:
        nome = gravar(d, novo_pedido(cenas=[(f"Frase bem comprida para ocupar espaço, número {i}, sem parar.", "", "")
                                           for i in range(6)]))
        lixo = d / "outro-arquivo"
        lixo.write_bytes(b"x" * 420_000)
        codigo, saida = executar("rodar", d)
        assert codigo == 1 and "disco está cheio" in saida and videos(d) == [], saida
        prontos = apoio.itens(d)
        assert prontos  # o que coube foi aproveitado
        lixo.unlink()
        subprocess.run(["mount", "-o", "remount,size=20m", d], check=True)
        assert executar("rodar", d)[0] == 0 and videos(d) == [f"{nome}.mp4"]
        assert prontos.items() <= apoio.itens(d).items()


def test_failed_write_keeps_the_previous_file(tmp_path, monkeypatch):
    pasta = Pasta(tmp_path)
    pasta.preparar()
    destino = pasta.saida / "x.txt"
    pasta.gravar(destino, b"antes")

    def cheio(fd):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr("producao.arquivos._gravar_no_disco", cheio)
    with pytest.raises(OSError):
        pasta.gravar(destino, b"depois")
    assert destino.read_bytes() == b"antes" and not list(pasta.tmp.iterdir())


# ---------------------------------------------------------------- trava
def test_second_run_in_the_same_folder_is_refused(tmp_path):
    gravar(tmp_path, novo_pedido())
    gravar(tmp_path / "outra", novo_pedido())
    marca = tmp_path / "marca"
    p = iniciar("rodar", tmp_path, falso={"falhas": [{"etapa": "imagem", "acao": "travar", "uma_vez": str(marca)}]})
    try:
        apoio.esperar(marca.exists)
        for comando in (["rodar", tmp_path], ["refazer", tmp_path / "pedido-1.json", "--cena", 1]):
            codigo, saida = executar(*comando)
            assert codigo == 4 and "Já há um comando em andamento" in saida and f"processo {p.pid}" in saida
        assert not (tmp_path / "trabalho/escolhas").exists()
        assert executar("rodar", tmp_path / "outra")[0] == 0  # outra pasta não é afetada
    finally:
        p.send_signal(signal.SIGINT)
        assert p.wait(10) == 130
    assert executar("rodar", tmp_path)[0] == 0


def test_abandoned_lock_does_not_block(tmp_path):
    gravar(tmp_path, novo_pedido())
    (tmp_path / "trabalho").mkdir()
    (tmp_path / "trabalho/trava").write_text(f"processo {os.getpid()}, desde ontem", encoding="utf-8")
    assert executar("rodar", tmp_path)[0] == 0


def test_folder_stays_locked_while_a_step_is_alive(tmp_path, monkeypatch):
    """Se a fila sumir e a etapa sobreviver, outra fila não pode mexer nos mesmos arquivos."""
    marca = tmp_path / "marca"
    monkeypatch.setenv("DML_FALSO", json.dumps({"falhas": [{"etapa": "imagem", "acao": "travar", "uma_vez": str(marca)}]}))
    pasta, outra, erros = Pasta(tmp_path), Pasta(tmp_path), []
    pasta.preparar()
    trava = pasta.travar()

    def etapa():
        try:
            executar_etapa(pasta, "imagem", [{"gerador": "falso", "itens": [{"chave": "0" * 64, "prompt": "x", "semente": 1}]}],
                           3, trava, pasta.logs / "x.log")
        except FalhaEtapa as e:
            erros.append(str(e))
    t = threading.Thread(target=etapa)
    t.start()
    apoio.esperar(marca.exists)
    os.close(trava)  # como na morte da fila: o arquivo fecha, sem destravar
    with pytest.raises(FilaOcupada):
        outra.travar()
    t.join()
    assert "tempo máximo" in erros[0]
    outra.travar()
    outra.destravar()


def test_shortcut_in_place_of_the_output_folder_is_refused(tmp_path):
    gravar(tmp_path / "fila", novo_pedido())
    (tmp_path / "fora").mkdir()
    (tmp_path / "fila/saida").symlink_to(tmp_path / "fora")
    codigo, saida = executar("rodar", tmp_path / "fila")
    assert codigo == 1 and "atalho" in saida and not list((tmp_path / "fora").iterdir())


def test_command_errors(tmp_path):
    assert executar("rodar", tmp_path / "nada")[0] == 2
    assert executar("rodar", tmp_path)[0] == 2  # sem pedidos
    assert executar("refazer", tmp_path / "x.json")[0] == 2
    assert executar("refazer", tmp_path / "x.json", "--frase", 1, "--cena", 1)[0] == 2
    assert executar("refazer", tmp_path / "x.json", "--frase", 1)[0] == 1


# ---------------------------------------------------------------- separação do aplicativo
def test_app_and_tool_never_import_each_other():
    import ast
    raiz = apoio.RAIZ
    for pasta, proibido in (("app", "producao"), ("tests", "producao"), ("producao", "app")):
        arquivos = list((raiz / pasta).rglob("*.py"))
        assert arquivos
        for f in arquivos:
            for no in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else \
                    [no.module or ""] if isinstance(no, ast.ImportFrom) and not no.level else []
                assert proibido not in {n.split(".")[0] for n in nomes}, f


def test_tool_uses_only_the_standard_library():
    codigo = ("import sys, pkgutil, importlib, producao\n"
              "for m in pkgutil.walk_packages(producao.__path__, 'producao.'):\n"
              "    if '.tests' not in m.name and not m.name.endswith('__main__'): importlib.import_module(m.name)\n"
              "print(*{n.split('.')[0] for n in sys.modules} - set(sys.stdlib_module_names) - {'producao', '__main__'})")
    r = subprocess.run([sys.executable, "-I", "-S", "-c", f"import sys; sys.path.insert(0, {str(apoio.RAIZ)!r})\n{codigo}"],
                       capture_output=True, text=True, encoding="utf-8")
    assert (r.returncode, r.stdout.strip()) == (0, ""), r.stderr


def test_root_pytest_collects_only_the_app():
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"], cwd=apoio.RAIZ,
                       capture_output=True, text=True, encoding="utf-8")
    assert "producao/" not in r.stdout  # em ambiente sem as dependências do aplicativo, a coleta para antes:
    projeto = tomllib.loads((apoio.RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert projeto["tool"]["pytest"]["ini_options"] == {"testpaths": ["tests"]}


def test_generated_files_stay_out_of_git(tmp_path):
    fila = tmp_path / "fila"
    gravar(fila, novo_pedido())
    assert executar("rodar", fila)[0] == 0
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    r = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", check=True)
    assert r.stdout.split() == ["??", "fila/pedido-1.json"]


def test_example_report_in_the_docs_matches_the_current_format():
    from producao import relatorio as rl
    pasta = apoio.RAIZ / "producao"
    exemplo = json.loads((pasta / "exemplo-relatorio.json").read_text(encoding="utf-8"))
    assert rl.texto(exemplo) == (pasta / "exemplo-relatorio.txt").read_text(encoding="utf-8")
