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


def test_list_is_pinned():
    dados = modelos.lista()
    assert {a.modelo for a in dados} == {"chatterbox", "realvis", "w2v", "whisper"}
    for a in dados:
        assert re.fullmatch(r"[0-9a-f]{64}", a.sha256) and a.tamanho > 0
        assert re.search(r"/resolve/[0-9a-f]{40}/", a.url)
    linhas = [x for x in modelos.REQUISITOS.read_text(encoding="utf-8").splitlines() if x and x[0] not in "#-"]
    assert linhas and all(re.fullmatch(r"[\w.-]+==[\w.+]+", x) for x in linhas)
