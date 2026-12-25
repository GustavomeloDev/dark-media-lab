"""Cada etapa roda em outro processo, com tempo máximo. Nada que aconteça lá derruba a fila."""
import ctypes
import errno
import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from producao.arquivos import ErroProducao, Pasta

RAIZ = Path(__file__).resolve().parents[1]
SAIDA_DISCO, SAIDA_MEMORIA = errno.ENOSPC, errno.ENOMEM


class Pausa(Exception):
    """Acabou o tempo deste bloco. O que ficou pronto está guardado; o próximo bloco continua dali."""


@dataclass(frozen=True)
class Prazo:
    """Relógio de um bloco: depois de `novo` nada mais começa; em `teto`, o que estiver em andamento é encerrado."""
    novo: float
    teto: float

    @classmethod
    def de(cls, minutos: float) -> "Prazo":
        # A folga cobre carregar o modelo com o disco frio (até 5 min) e a imagem mais lenta (uns 4 min).
        agora = time.time()
        return cls(agora + 60 * max(minutos - 8, minutos * 0.6), agora + 60 * minutos)

    def acabou(self) -> bool:
        return time.time() >= self.novo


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


def _memoria(pid: int) -> int:
    """Memória em uso, em bytes, sem contar duas vezes o que é compartilhado."""
    try:
        for linha in Path(f"/proc/{pid}/smaps_rollup").read_text(encoding="ascii").splitlines():
            if linha.startswith("Pss:"):
                return int(linha.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return 0


def _esperar(processos: list[subprocess.Popen], limite_s: float, medida: dict) -> None:
    fim = time.monotonic() + limite_s
    while vivos := [p for p in processos if p.poll() is None]:
        medida["pico_bytes"] = max(medida.get("pico_bytes", 0), sum(_memoria(p.pid) for p in vivos))
        resta = fim - time.monotonic()
        try:
            vivos[0].wait(timeout=max(0, min(1, resta)))
        except subprocess.TimeoutExpired:
            if resta <= 1:
                raise


def executar(pasta: Pasta, etapa: str, tarefas: list[dict], limite_s: float, trava: int, log: Path,
             medida: dict | None = None) -> None:
    """Um processo por tarefa, ao mesmo tempo. Devolve sem erro só se todos terminaram bem dentro do tempo.

    Se um cair, os outros vão até o fim: o que eles entregarem não precisa ser refeito."""
    log.parent.mkdir(parents=True, exist_ok=True)
    caminhos, processos = [], []
    try:
        with open(log, "ab") as saida:
            for tarefa in tarefas:
                caminho = pasta.temporario(".tarefa.json")
                caminhos.append(caminho)
                caminho.write_text(json.dumps({**tarefa, "etapa": etapa, "pasta": str(pasta.raiz), "pai": os.getpid(),
                                               "processos": len(tarefas)}), encoding="utf-8")
                # A etapa herda a trava: enquanto ela existir, outro `rodar` não entra na pasta.
                processos.append(subprocess.Popen(
                    [sys.executable, "-m", "producao.etapa", str(caminho)], cwd=RAIZ, stdout=saida, stderr=saida,
                    stdin=subprocess.DEVNULL, start_new_session=True, pass_fds=[trava],
                    env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}))
        _esperar(processos, limite_s, {} if medida is None else medida)
    except subprocess.TimeoutExpired:
        raise FalhaEtapa(f"passou do tempo máximo ({limite_s:g} s) e foi encerrada") from None
    finally:
        for p in processos:
            try:
                os.killpg(p.pid, signal.SIGKILL)  # inclui o ffmpeg, se houver
            except ProcessLookupError:
                pass
        for p in processos:
            p.wait()
        for caminho in caminhos:
            caminho.unlink(missing_ok=True)
    codigos = [p.returncode for p in processos if p.returncode]
    if codigos:
        _explicar(SAIDA_DISCO if SAIDA_DISCO in codigos else codigos[0], log)


def _explicar(codigo: int, log: Path) -> None:
    if codigo == SAIDA_DISCO:
        raise FalhaEtapa("o disco está cheio; libere espaço e rode de novo", repetir=False)
    if codigo == SAIDA_MEMORIA:
        raise FalhaEtapa("faltou memória")
    if codigo == -signal.SIGKILL:
        raise FalhaEtapa("foi encerrada pelo sistema, provavelmente por falta de memória")
    detalhe = f"o processo caiu (sinal {-codigo})" if codigo < 0 else ultima_linha(log) or f"código {codigo}"
    raise FalhaEtapa(detalhe)
