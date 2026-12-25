"""Gerador falso: tons e cores no lugar de voz e imagens, para exercitar a fila sem modelos.

A variável DML_FALSO (JSON) simula problemas; só este gerador a lê:
  {"reprovar": ["texto"], "limites": {"imagem": 2}, "processos": {"narracao": 2},
   "lento": true, "demora": {"rascunho": 1.5},
   "falhas": [{"etapa": "imagem", "contem": "trecho", "acao": "morrer", "uma_vez": "/caminho/marca"}]}
"""
import array
import errno
import hashlib
import io
import json
import math
import os
import resource
import signal
import struct
import sys
import time
import wave
import zlib
from pathlib import Path

from producao import midia

AVISO = "GERADOR FALSO: vídeo de teste, com tons e cores no lugar da voz e das imagens."
# Entram na identificação de cada item: mudar algo aqui refaz só o que depende disso.
IDENTIDADE = {
    "narracao": {"gerador": "falso", "versao": 1, "hz": 24000},
    "conferencia": {"gerador": "falso", "versao": 1},
    "imagem": {"gerador": "falso", "versao": 1, "tamanho": [90, 160]},
    "montagem": {"gerador": "falso", "versao": 1, "pausa_s": 0.3, "borda_s": 0.2},
}
IDENTIDADE["rascunho"] = {**IDENTIDADE["imagem"], "rascunho": True}
FORMATO = {"largura": 1080, "altura": 1920, "fps": 30}
_CONFIG = json.loads(os.environ.get("DML_FALSO", "{}"))
_demora = 0
# Tempo máximo do processo: (fixo, por item), em segundos.
LIMITES = {"narracao": (30, 5), "conferencia": (30, 5), "imagem": (30, 5), "montagem": (120, 5), "rascunho": (30, 5)}
LIMITES.update({etapa: (s, 0) for etapa, s in _CONFIG.get("limites", {}).items()})


def _falha(etapa: str, conteudo: str) -> None:
    for f in _CONFIG.get("falhas", []):
        if f["etapa"] != etapa or f.get("contem", "") not in conteudo:
            continue
        if marca := f.get("uma_vez"):
            if os.path.exists(marca):
                continue
            Path(marca).touch()
        acao = f["acao"]
        if acao == "morrer":  # o que o Linux faz quando falta memória
            os.kill(os.getpid(), signal.SIGKILL)
        elif acao == "travar":
            time.sleep(600)
        elif acao == "memoria":
            resource.setrlimit(resource.RLIMIT_AS, (400 * 2**20, 400 * 2**20))
            bytearray(2**30)
        elif acao == "disco":
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        raise RuntimeError("falha simulada")


def verificar(etapas: list[str]) -> None:
    """O gerador real avisa aqui, antes de começar, se faltar biblioteca ou modelo."""


def processos(etapa: str) -> int:
    """Quantos processos dividem os itens desta etapa ao mesmo tempo."""
    return _CONFIG.get("processos", {}).get(etapa, 1)


def rapido() -> bool:
    """O processador calcula em 16 bits? Sem isso, as imagens demoram várias vezes mais."""
    return not _CONFIG.get("lento")


def preparar(etapa: str, processos: int = 1) -> None:
    """O gerador real carrega aqui o modelo da etapa."""
    global _demora
    _demora = _CONFIG.get("demora", {}).get(etapa, 0)


def _wav(amostras: array.array, hz: int) -> bytes:
    if sys.byteorder == "big":
        amostras.byteswap()
    saida = io.BytesIO()
    with wave.open(saida, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes(amostras.tobytes())
    return saida.getvalue()


def narrar(texto: str, semente: int) -> bytes:
    _falha("narracao", texto)
    hz = IDENTIDADE["narracao"]["hz"]
    n, tom = int(hz * min(0.2 + 0.01 * len(texto), 3)), 200 + semente % 400
    return _wav(array.array("h", (int(8000 * math.sin(2 * math.pi * tom * i / hz)) for i in range(n))), hz)


def conferir(audio: Path, texto: str) -> dict:
    _falha("conferencia", texto)
    aprovada = not any(t in texto for t in _CONFIG.get("reprovar", []))
    nota = hashlib.sha256(audio.read_bytes()).digest()[0] / 255
    n = len(texto.split())
    with wave.open(str(audio)) as w:
        passo = w.getnframes() / w.getframerate() / max(n, 1)
    return {"aprovada": aprovada, "nota": nota, "ouvido": texto if aprovada else "(simulado) outra coisa",
            "motivo": "" if aprovada else "reprovação simulada",
            "palavras": [[round(i * passo, 3), round((i + 1) * passo, 3)] for i in range(n)]}


def imaginar(prompt: str, semente: int) -> bytes:
    _falha("imagem", prompt)
    time.sleep(_demora)
    largura, altura = IDENTIDADE["imagem"]["tamanho"]
    linha = b"\0" + (semente % 2**24).to_bytes(3, "big") * largura

    def bloco(tipo: bytes, dados: bytes) -> bytes:
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados))
    return (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(linha * altura)) + bloco(b"IEND", b""))


def avisos_da_imagem(prompt: str) -> list[str]:
    """O que o usuário precisa saber sobre como o prompt foi lido."""
    return []


def montar(plano: dict, destino: Path) -> dict:
    """Grava o MP4 em `destino` e devolve os tempos de cada frase e cena. O gerador real devolve também avisos,
    legendas e a folha de cenas."""
    _falha("montagem", json.dumps(plano, ensure_ascii=False))
    hz, fps = IDENTIDADE["narracao"]["hz"], FORMATO["fps"]
    pausa, borda = (int(IDENTIDADE["montagem"][k] * hz) for k in ("pausa_s", "borda_s"))
    som, frases, inicio_cena = array.array("h", bytes(2 * borda)), [], {}
    for f in plano["frases"]:
        with wave.open(f["audio"]) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (hz, 1, 2):
                raise midia.MidiaInvalida("o áudio de uma frase não está no formato esperado")
            fala = array.array("h", w.readframes(w.getnframes()))
        if sys.byteorder == "big":
            fala.byteswap()
        inicio_cena.setdefault(f["cena"], len(som) if frases else 0)
        frases.append([round(len(som) / hz, 2), round((len(som) + len(fala)) / hz, 2)])
        som += fala
        som.extend(bytes(pausa))
    quadros = math.ceil(len(som) * fps / hz)
    som.extend(bytes(quadros * hz // fps - len(som)))
    faixa = destino.with_suffix(".wav")
    faixa.write_bytes(_wav(som, hz))
    cortes = [round(inicio_cena[i] * fps / hz) for i in range(len(plano["cenas"]))] + [quadros]
    entradas, filtros = [], []
    for i, cena in enumerate(plano["cenas"]):
        imagem = cena["imagem"]
        if imagem is None:  # cartão
            imagem = destino.with_suffix(f".{i}.png")
            imagem.write_bytes(imaginar("", 0x202030))
        entradas += ["-loop", "1", "-framerate", str(fps), "-i", str(imagem)]
        filtros.append(f"[{i}:v]trim=end_frame={cortes[i + 1] - cortes[i]},setpts=PTS-STARTPTS,"
                       f"scale={FORMATO['largura']}:{FORMATO['altura']},setsar=1,format=yuv420p[v{i}]")
    n = len(filtros)
    filtros.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1[v]")
    midia.ffmpeg(*entradas, "-i", str(faixa), "-filter_complex", ";".join(filtros), "-map", "[v]", "-map", f"{n}:a",
                 "-c:v", "libx264", "-preset", "ultrafast", "-r", str(fps), "-c:a", "aac", "-ar", "48000",
                 "-movflags", "+faststart", str(destino))
    return {"quadros": quadros, "duracao_s": round(quadros / fps, 2), "frases": frases,
            "cenas": [round(c / fps, 2) for c in cortes[:-1]]}
