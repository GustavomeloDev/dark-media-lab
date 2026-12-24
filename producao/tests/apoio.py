"""Roda a ferramenta de verdade, em outro processo, com o gerador falso."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from producao.pedido import integridade

RAIZ = Path(__file__).resolve().parents[2]
CENAS = (("Primeira frase. Segunda frase?", "Título\nDetalhe", "a calm sea"),
         ("Terceira frase.", "Outro título", "a small boat"))


def novo_pedido(id=1, cenas=CENAS, titulo="Título de teste") -> dict:
    p = {"tipo": "dml-pedido-producao", "versao": 1,
         "roteiro": {"id": id, "titulo": titulo, "aprovado_em": "2026-12-24T03:00:00Z"},
         "cenas": [{"ordem": i, "narracao": n, "texto_na_tela": t, "prompt_imagem": g}
                   for i, (n, t, g) in enumerate(cenas, 1)]}
    return selar(p)


def selar(p: dict) -> dict:
    return {**p, "integridade": integridade(p)}


def gravar(pasta: Path, p: dict, nome: str | None = None) -> str:
    """Devolve a base do nome dos arquivos de saída."""
    pasta.mkdir(exist_ok=True)
    (pasta / (nome or f"pedido-{p['roteiro']['id']}.json")).write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    return f"pedido-{p['roteiro']['id']}-{p['integridade'][7:15]}"


def _ambiente(falso, caminho) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "DML_FALSO"} | {"PYTHONIOENCODING": "utf-8"}
    if falso:
        env["DML_FALSO"] = json.dumps(falso)
    if caminho:
        env["PATH"] = f"{caminho}{os.pathsep}{env['PATH']}"
    return env


def iniciar(*args, falso=None, caminho=None) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-m", "producao", *map(str, args)], cwd=RAIZ, env=_ambiente(falso, caminho),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")


def executar(*args, falso=None, caminho=None) -> tuple[int, str]:
    p = iniciar(*args, falso=falso, caminho=caminho)
    saida = p.communicate(timeout=100)[0]
    return p.returncode, saida


def relatorio(pasta: Path, nome: str) -> dict:
    return json.loads((pasta / "saida" / f"{nome}-relatorio.json").read_text(encoding="utf-8"))


def videos(pasta: Path) -> list[str]:
    return sorted(p.name for p in (pasta / "saida").glob("*.mp4"))


def itens(pasta: Path) -> dict[str, int]:
    """Cada item pronto e quando foi gravado: o que muda aqui foi refeito."""
    return {str(p.relative_to(pasta)): p.stat().st_mtime_ns for p in (pasta / "trabalho" / "itens").rglob("*.*")
            if p.suffix in (".wav", ".png")}


def esperar(condicao, limite=20):
    fim = time.monotonic() + limite
    while not (r := condicao()):
        assert time.monotonic() < fim, "tempo esgotado"
        time.sleep(0.02)
    return r


def vivo(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def ffmpeg_de_mentira(pasta: Path, corpo: str) -> Path:
    """Um `ffmpeg` que vem antes do verdadeiro no PATH. $saida é o arquivo de destino."""
    pasta.mkdir(exist_ok=True)
    (pasta / "ffmpeg").write_text(f'#!/bin/bash\nfor saida; do :; done\n{corpo}\n', encoding="utf-8")
    (pasta / "ffmpeg").chmod(0o755)
    return pasta


def midia_inteira(video: Path) -> None:
    """Decodifica o vídeo todo: qualquer pedaço faltando vira erro."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", video, "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and not r.stderr, r.stderr
