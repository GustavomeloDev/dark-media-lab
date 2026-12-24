"""Cada etapa roda em outro processo, com tempo máximo. Nada que aconteça lá derruba a fila."""
import ctypes
import errno
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from producao.arquivos import ErroProducao, Pasta

RAIZ = Path(__file__).resolve().parents[1]
SAIDA_DISCO, SAIDA_MEMORIA = errno.ENOSPC, errno.ENOMEM


class FalhaEtapa(ErroProducao):
    def __init__(self, mensagem: str, repetir: bool = True):
        super().__init__(mensagem)
        self.repetir = repetir


def morrer_com_o_pai() -> None:
    """Se quem me criou for encerrado à força, o Linux me encerra também: não sobra gerador rodando sozinho."""
    if sys.platform == "linux":
        ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG


def ultima_linha(log: Path) -> str:
    try:
        linhas = log.read_bytes()[-2000:].decode("utf-8", "replace").strip().splitlines()
        return linhas[-1].removeprefix("producao.midia.MidiaInvalida: ")[:300] if linhas else ""
    except OSError:
        return ""


def executar(pasta: Pasta, etapa: str, tarefa: dict, limite_s: float, trava: int, log: Path) -> None:
    """Devolve sem erro só se o processo terminou bem dentro do tempo."""
    caminho = pasta.temporario(".tarefa.json")
    caminho.write_text(json.dumps({**tarefa, "etapa": etapa, "pasta": str(pasta.raiz), "pai": os.getpid()}),
                       encoding="utf-8")
    log.parent.mkdir(parents=True, exist_ok=True)
    p = None
    try:
        with open(log, "ab") as saida:
            # A etapa herda a trava: enquanto ela existir, outro `rodar` não entra na pasta.
            p = subprocess.Popen([sys.executable, "-m", "producao.etapa", str(caminho)], cwd=RAIZ, stdout=saida,
                                 stderr=saida, stdin=subprocess.DEVNULL, start_new_session=True, pass_fds=[trava],
                                 env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
        codigo = p.wait(timeout=limite_s)
    except subprocess.TimeoutExpired:
        raise FalhaEtapa(f"passou do tempo máximo ({limite_s:g} s) e foi encerrada") from None
    finally:
        if p is not None:
            try:
                os.killpg(p.pid, signal.SIGKILL)  # inclui o ffmpeg, se houver
            except ProcessLookupError:
                pass
            p.wait()
        caminho.unlink(missing_ok=True)
    if codigo == 0:
        return
    if codigo == SAIDA_DISCO:
        raise FalhaEtapa("o disco está cheio; libere espaço e rode de novo", repetir=False)
    if codigo == SAIDA_MEMORIA:
        raise FalhaEtapa("faltou memória")
    if codigo == -signal.SIGKILL:
        raise FalhaEtapa("foi encerrada pelo sistema, provavelmente por falta de memória")
    detalhe = f"o processo caiu (sinal {-codigo})" if codigo < 0 else ultima_linha(log) or f"código {codigo}"
    raise FalhaEtapa(detalhe)
