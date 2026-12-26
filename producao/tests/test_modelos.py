"""O download dos modelos, com um servidor local no lugar da internet."""
import hashlib
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from producao import modelos
from producao.arquivos import ErroProducao

DADOS = bytes(range(256)) * 40  # 10.240 bytes


@pytest.fixture
def servidor(monkeypatch, tmp_path):
    """Entrega DADOS por trechos; `falhas` são as respostas ruins das próximas vezes."""
    pedidos, falhas = [], []

    class Resposta(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            de, ate = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers["Range"]).groups())
            pedidos.append((de, ate))
            falha = falhas.pop(0) if falhas else None
            if isinstance(falha, int):
                self.send_error(falha)
                return
            corpo = DADOS[de:ate + 1]
            self.send_response(200 if falha == "inteiro" else 206)
            self.send_header("Content-Range", f"bytes {de}-{ate}/{len(DADOS)}")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo[:len(corpo) // 2] if falha == "queda" else b"?" * len(corpo) if falha == "troca" else corpo)

    s = ThreadingHTTPServer(("127.0.0.1", 0), Resposta)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    arquivo = modelos.Arquivo("voz", "a.bin", f"http://127.0.0.1:{s.server_port}/a.bin", len(DADOS),
                              hashlib.sha256(DADOS).hexdigest())
    monkeypatch.setattr(modelos, "lista", lambda: [arquivo])
    monkeypatch.setattr(modelos, "PARTE", 4096)
    monkeypatch.setattr(modelos, "bibliotecas_erradas", lambda: [])
    monkeypatch.setattr(modelos.time, "sleep", lambda s: None)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield pedidos, falhas, arquivo
    s.shutdown()
    s.server_close()


def baixar(pasta):
    modelos.baixar(pasta, avisar=lambda t: None)


def test_download_comes_in_parts_and_is_checked(servidor, tmp_path):
    baixar(tmp_path)
    assert servidor[0] == [(0, 4095), (4096, 8191), (8192, 10239)]
    assert (tmp_path / "voz" / "a.bin").read_bytes() == DADOS
    assert not (tmp_path / "parcial").exists() and (tmp_path / ".gitignore").read_text(encoding="utf-8") == "*\n"
    modelos.verificar(tmp_path)
    baixar(tmp_path)
    assert len(servidor[0]) == 3  # nada é baixado de novo


def test_interrupted_download_continues_where_it_stopped(servidor, tmp_path, monkeypatch):
    pedidos, falhas, arquivo = servidor
    original = modelos._parte
    monkeypatch.setattr(modelos, "_parte", lambda u, i, f: original(u, i, f) if i < 4096 else (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        baixar(tmp_path)
    monkeypatch.setattr(modelos, "_parte", original)
    pedidos.clear()
    baixar(tmp_path)
    assert pedidos == [(4096, 8191), (8192, 10239)] and (tmp_path / "voz" / "a.bin").read_bytes() == DADOS


def test_dropped_connection_and_busy_server_are_retried(servidor, tmp_path):
    servidor[1].extend(["queda", 503, 429, None])
    baixar(tmp_path)
    assert servidor[0][:4] == [(0, 4095), (2048, 6143), (2048, 6143), (2048, 6143)]
    assert (tmp_path / "voz" / "a.bin").read_bytes() == DADOS


@pytest.mark.parametrize("falhas, mensagem", [
    ([404], "recusou"), (["inteiro"], "não entregou o trecho"), ([500] * 5, "5 vezes"), (["troca"], "não confere"),
])
def test_bad_download_never_becomes_a_model(servidor, tmp_path, falhas, mensagem):
    servidor[1].extend(falhas)
    with pytest.raises(ErroProducao, match=mensagem):
        baixar(tmp_path)
    assert not (tmp_path / "voz" / "a.bin").exists()
    with pytest.raises(ErroProducao, match="baixar-modelos"):
        modelos.verificar(tmp_path)
    baixar(tmp_path)  # depois do problema, funciona
    modelos.verificar(tmp_path)


def test_changed_model_is_noticed_and_fixed(servidor, tmp_path):
    baixar(tmp_path)
    (tmp_path / "voz" / "a.bin").write_bytes(b"x" * len(DADOS))
    with pytest.raises(ErroProducao, match="faltam modelos, ou mudaram"):
        modelos.verificar(tmp_path)
    baixar(tmp_path)
    assert (tmp_path / "voz" / "a.bin").read_bytes() == DADOS


def test_copied_model_is_checked_without_download(servidor, tmp_path):
    (tmp_path / "voz").mkdir()
    (tmp_path / "voz" / "a.bin").write_bytes(DADOS)
    baixar(tmp_path)
    assert servidor[0] == []
    modelos.verificar(tmp_path)


def test_disk_space_is_checked_first(servidor, tmp_path, monkeypatch):
    monkeypatch.setattr(modelos, "FOLGA", 2**62)
    with pytest.raises(ErroProducao, match="disco"):
        baixar(tmp_path)
    assert servidor[0] == []


def test_models_are_found_where_the_cloud_script_leaves_them(tmp_path, monkeypatch):
    monkeypatch.delenv("DML_MODELOS", raising=False)
    monkeypatch.setattr(modelos, "AQUI", tmp_path)
    monkeypatch.setattr(modelos, "NUVEM", tmp_path / "nuvem")
    assert modelos.pasta_padrao() == tmp_path / "modelos"
    (tmp_path / "nuvem").mkdir()
    assert modelos.pasta_padrao() == tmp_path / "nuvem"
    (tmp_path / "modelos").mkdir()
    assert modelos.pasta_padrao() == tmp_path / "modelos"


def test_list_is_pinned():
    dados = modelos.lista()
    assert {a.modelo for a in dados} == {"chatterbox", "realvis", "w2v", "whisper"}
    for a in dados:
        assert re.fullmatch(r"[0-9a-f]{64}", a.sha256) and a.tamanho > 0
        assert re.search(r"/resolve/[0-9a-f]{40}/", a.url)
    linhas = [x for x in modelos.REQUISITOS.read_text(encoding="utf-8").splitlines() if x and x[0] not in "#-"]
    assert linhas and all(re.fullmatch(r"[\w.-]+==[\w.+]+", x) for x in linhas)


# ---- vários trechos ao mesmo tempo
@pytest.fixture
def em_trechos(servidor, monkeypatch):
    """DADOS dividido em cinco trechos de 2.048 bytes."""
    monkeypatch.setattr(modelos, "PARTE", 1024)
    monkeypatch.setattr(modelos, "TRECHO", 2048)
    return servidor


def test_big_file_comes_in_pieces_at_the_same_time(em_trechos, tmp_path, monkeypatch):
    juntos, original = threading.Barrier(5, timeout=10), modelos._parte

    def parte(url, inicio, fim):
        if inicio % 2048 == 0:
            juntos.wait()  # só passa se os cinco trechos estiverem sendo baixados juntos
        return original(url, inicio, fim)
    monkeypatch.setattr(modelos, "_parte", parte)
    baixar(tmp_path)
    assert sorted(em_trechos[0]) == [(i, i + 1023) for i in range(0, 10240, 1024)]
    assert (tmp_path / "voz" / "a.bin").read_bytes() == DADOS and not (tmp_path / "parcial").exists()


def test_failed_piece_keeps_the_others(em_trechos, tmp_path, monkeypatch):
    pedidos, _, _ = em_trechos
    original = modelos._parte
    monkeypatch.setattr(modelos, "CONEXOES", 1)

    def parte(url, inicio, fim):
        if inicio == 5120:
            raise KeyboardInterrupt
        return original(url, inicio, fim)
    monkeypatch.setattr(modelos, "_parte", parte)
    with pytest.raises(KeyboardInterrupt):
        baixar(tmp_path)
    monkeypatch.setattr(modelos, "_parte", original)
    primeira = list(pedidos)  # outro trecho pode avançar um pouco antes de parar; o que ele trouxe também fica
    pedidos.clear()
    baixar(tmp_path)
    assert {(i, i + 1023) for i in range(0, 5120, 1024)} <= set(primeira)
    assert sorted(primeira + pedidos) == [(i, i + 1023) for i in range(0, 10240, 1024)]  # nada duas vezes, nada faltando
    assert (tmp_path / "voz" / "a.bin").read_bytes() == DADOS


@pytest.mark.parametrize("junto, resto", [
    (2048 + 700, {1: 2048, 2: 2048, 3: 2048, 4: 2048}),  # interrompido ao emendar o segundo trecho
    (4096, {2: 2048, 3: 2048, 4: 2048}), (4096, {1: 2048, 2: 2048, 3: 2048, 4: 2048}), (10240, {}),
    (5000, {}),  # parcial da versão que baixava em sequência
])
def test_interrupted_joining_loses_nothing(em_trechos, tmp_path, junto, resto):
    parcial = tmp_path / "parcial" / em_trechos[2].sha256
    parcial.parent.mkdir()
    parcial.write_bytes(DADOS[:junto])
    for i, n in resto.items():
        parcial.with_name(f"{parcial.name}.{i}").write_bytes(DADOS[i * 2048:i * 2048 + n])
    baixar(tmp_path)
    assert (tmp_path / "voz" / "a.bin").read_bytes() == DADOS and not (tmp_path / "parcial").exists()
    assert all(de >= junto // 2048 * 2048 for de, _ in em_trechos[0]) and bool(em_trechos[0]) == (junto == 5000)


def test_error_names_the_address_that_failed(servidor, tmp_path, monkeypatch):
    """O endereço para onde o Hugging Face manda não está na lista de ninguém: a mensagem tem de dizer qual é."""
    class Abridor:
        def __init__(self, desvio):
            self.desvio = desvio

        def open(self, pedido, timeout):
            self.desvio.destino = "https://us.aws.cdn.hf.co/x?assinatura=longa"
            raise OSError("Tunnel connection failed: 403 Forbidden")
    monkeypatch.setattr(modelos.urllib.request, "build_opener", Abridor)
    with pytest.raises(ErroProducao, match=r"conexão com us\.aws\.cdn\.hf\.co falhou 5 vezes.*precisa estar liberado") as e:
        baixar(tmp_path)
    assert "assinatura" not in str(e.value)


# ---- arquivos diferentes com o mesmo conteúdo: os dois tokenizadores do RealVis
PARES = [("tokenizer/vocab.json", "tokenizer_2/vocab.json"), ("tokenizer/merges.txt", "tokenizer_2/merges.txt")]


def par(monkeypatch, um, nomes):
    """Os dois arquivos do par, baixados sempre no mesmo ponto."""
    monkeypatch.setattr(modelos, "lista", lambda: [modelos.Arquivo("realvis", n, um.url, um.tamanho, um.sha256) for n in nomes])
    juntos, original = threading.Barrier(2, timeout=10), modelos._parte

    def parte(url, inicio, fim):
        juntos.wait()
        return original(url, inicio, fim)
    monkeypatch.setattr(modelos, "_parte", parte)
    return original


def test_every_model_file_has_its_own_partial(tmp_path):
    arquivos = modelos.lista()
    iguais = {}
    for a in arquivos:
        iguais.setdefault(a.sha256, []).append(a.nome)
    assert sorted(tuple(n) for n in iguais.values() if len(n) > 1) == sorted(PARES)
    assert len({modelos._parcial(tmp_path, a, arquivos) for a in arquivos}) == len(arquivos)


@pytest.mark.parametrize("nomes", PARES)
def test_files_with_the_same_content_at_the_same_time(servidor, tmp_path, monkeypatch, nomes):
    par(monkeypatch, servidor[2], nomes)
    baixar(tmp_path)
    assert all((tmp_path / "realvis" / n).read_bytes() == DADOS for n in nomes)
    assert not (tmp_path / "parcial").exists()
    modelos.verificar(tmp_path)


@pytest.mark.parametrize("nomes", PARES)
def test_interrupted_pair_continues_and_leaves_no_partial(servidor, tmp_path, monkeypatch, nomes):
    pedidos, _, um = servidor
    original = par(monkeypatch, um, nomes)
    juntos = modelos._parte

    def cai(url, inicio, fim):
        if inicio == 8192:
            raise KeyboardInterrupt
        return juntos(url, inicio, fim)
    monkeypatch.setattr(modelos, "_parte", cai)
    with pytest.raises(KeyboardInterrupt):
        baixar(tmp_path)
    parciais = {p.name: p.stat().st_size for p in (tmp_path / "parcial").iterdir()}
    assert parciais == {um.sha256: 8192, f"{um.sha256}-1": 8192}
    # O primeiro fica pronto antes; o segundo ainda acha o próprio parcial.
    pronto = tmp_path / "realvis" / nomes[0]
    pronto.parent.mkdir(parents=True)
    (tmp_path / "parcial" / um.sha256).unlink()
    pronto.write_bytes(DADOS)
    monkeypatch.setattr(modelos, "_parte", original)
    pedidos.clear()
    baixar(tmp_path)
    assert pedidos == [(8192, 10239)] and (tmp_path / "realvis" / nomes[1]).read_bytes() == DADOS
    assert not (tmp_path / "parcial").exists()


def test_interrupted_pair_continues_together(servidor, tmp_path, monkeypatch):
    pedidos, _, um = servidor
    par(monkeypatch, um, PARES[0])
    (tmp_path / "parcial").mkdir()
    for nome in (um.sha256, f"{um.sha256}-1"):
        (tmp_path / "parcial" / nome).write_bytes(DADOS[:4096])
    baixar(tmp_path)
    assert sorted(pedidos) == [(4096, 8191)] * 2 + [(8192, 10239)] * 2 and not (tmp_path / "parcial").exists()
