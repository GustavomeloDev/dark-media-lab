"""Conferência dos arquivos gerados e chamada do ffmpeg."""
import errno
import io
import json
import os
import subprocess
import wave
from pathlib import Path

from producao.processos import morrer_com_o_pai


class MidiaInvalida(Exception):
    pass


def conferir_wav(dados: bytes) -> float:
    """Duração em segundos."""
    try:
        with wave.open(io.BytesIO(dados)) as w:
            quadros = len(w.readframes(w.getnframes())) // (w.getsampwidth() * w.getnchannels())
            if quadros and quadros == w.getnframes():
                return round(quadros / w.getframerate(), 3)
    except (wave.Error, EOFError):
        pass
    raise MidiaInvalida("o gerador entregou um áudio vazio ou incompleto")


def conferir_png(dados: bytes) -> None:
    if not (dados.startswith(b"\x89PNG\r\n\x1a\n") and dados.endswith(b"IEND\xaeB`\x82")):
        raise MidiaInvalida("o gerador entregou uma imagem vazia ou incompleta")


def _conferir(nome: str, codigo: int, stderr: bytes) -> None:
    erro = stderr.decode("utf-8", "replace").strip()
    if codigo:
        if os.strerror(errno.ENOSPC) in erro or "No space left on device" in erro:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        raise MidiaInvalida(f"{nome} falhou: {erro.splitlines()[-1][:200] if erro else f'código {codigo}'}")


def _rodar(args: list[str]) -> subprocess.CompletedProcess:
    r = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, preexec_fn=morrer_com_o_pai)
    _conferir(args[0], r.returncode, r.stderr)
    return r


def conferir_saida(nome: str, processo: subprocess.Popen) -> None:
    """Fecha a entrada de um programa que recebia dados e explica se ele falhou."""
    try:
        erro = processo.communicate()[1]
    except BrokenPipeError:
        erro = processo.stderr.read()
    _conferir(nome, processo.wait(), erro)


def ffmpeg(*args: str) -> None:
    _rodar(["ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error", *args])


def ffmpeg_mensagens(*args: str) -> str:
    """O que o ffmpeg escreve sobre o arquivo, como o volume medido."""
    return _rodar(["ffmpeg", "-nostdin", "-hide_banner", *args]).stderr.decode("utf-8", "replace")


def sondar(video: Path) -> dict:
    return json.loads(_rodar(["ffprobe", "-v", "error", "-count_packets", "-show_streams", "-show_format",
                              "-of", "json", str(video)]).stdout.decode("utf-8", "replace"))


def conferir_video(video: Path, largura: int, altura: int, fps: int, quadros: int) -> None:
    """O MP4 só é publicado se tiver um vídeo e um áudio, no formato e com a duração esperados."""
    info = sondar(video)
    por_tipo = {s["codec_type"]: s for s in info["streams"]}
    v, a = por_tipo.get("video", {}), por_tipo.get("audio", {})
    lido = (len(info["streams"]), v.get("codec_name"), v.get("width"), v.get("height"), v.get("pix_fmt"),
            v.get("r_frame_rate"), int(v.get("nb_read_packets", 0)), a.get("codec_name"))
    esperado = (2, "h264", largura, altura, "yuv420p", f"{fps}/1", quadros, "aac")
    if lido != esperado:
        raise MidiaInvalida(f"o MP4 saiu diferente do esperado: {lido}, deveria ser {esperado}")
    if abs(float(a.get("duration", 0)) - quadros / fps) > 0.1:
        raise MidiaInvalida("o áudio do MP4 não tem a duração do vídeo")
