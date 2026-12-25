"""Mede de novo as regras da conferência: gera as frases de frases.json, faz os defeitos editados e conta os erros.

    .venv-producao/bin/python -m producao.tests_modelos.medir <pasta> <ajuste|medida1|medida2>

Demora cerca de uma hora e continua de onde parou. Mudou uma regra? Ajuste olhando só `ajuste` e, no fim, meça em
frases novas: um conjunto que já serviu para escolher uma regra não mede mais nada."""
import json
import os
import sys
from pathlib import Path

from producao import comparar
from producao.geradores import real
from producao.leitura import falado, limpar


def editar(origem: Path, tempos: list, palavras: list[str], k: int) -> dict:
    """Defeitos feitos no próprio áudio: não dependem de a voz obedecer."""
    import numpy as np
    import soundfile
    onda, hz = soundfile.read(origem)

    def ate(s: float) -> int:
        return int(s * hz)
    inicio, fim = tempos[-1]
    i = 2 + k % max(1, len(palavras) - 4)
    a, b = ate(tempos[i][0] - .02), ate(tempos[i + 1][0] - .02)
    return {"cortada": (onda[:ate(inicio + (fim - inicio) * (.45 if k % 2 else .65))], hz),
            "falta": (np.concatenate([onda[:a], onda[b:]]), hz),
            "repete": (np.concatenate([onda[:b], onda[a:]]), hz)}


def main(pasta: Path, conjunto: str) -> None:
    import soundfile
    pasta.mkdir(parents=True, exist_ok=True)
    frases = [f for f in json.loads(Path(__file__).with_name("frases.json").read_text(encoding="utf-8")) if f[0] == conjunto]
    faltam = [f for f in frases if not (pasta / f"{f[1]}.wav").exists()]
    if faltam:
        real.preparar("narracao")
    for n, (_, nome, _, _, dito, semente) in enumerate(faltam, 1):
        novo = pasta / f"{nome}.tmp"
        novo.write_bytes(real.narrar(dito, semente))
        os.replace(novo, pasta / f"{nome}.wav")
        print(f"voz {n}/{len(faltam)}", flush=True)
    real.preparar("conferencia")
    notas, editar_ate = {}, {"ajuste": 8, "medida1": 12, "medida2": 0}[conjunto]

    def conferir(nome: str, tipo: str, esperado: str) -> dict:
        texto, guardado = falado(esperado), pasta / f"{nome}.json"
        ouvido = json.loads(guardado.read_text(encoding="utf-8")) if guardado.exists() else \
            real._modelo.ouvir(pasta / f"{nome}.wav", texto)
        guardado.write_text(json.dumps(ouvido, ensure_ascii=False), encoding="utf-8")
        r = comparar.decidir(texto, ouvido)
        certo = r["aprovada"] == (tipo == "certo")
        soma = notas.setdefault(tipo, [0, 0])
        soma[0] += certo
        soma[1] += 1
        if not certo:
            print("ALARME FALSO" if tipo == "certo" else "PASSOU", nome, esperado, "|", r["motivo"], flush=True)
        return ouvido

    k = 0
    for _, nome, tipo, esperado, _, _ in frases:
        ouvido = conferir(nome, tipo, esperado)
        if nome[0] in "AB" and tipo == "certo" and "segue viagem" not in esperado and k < editar_ate:
            for defeito, (onda, hz) in editar(pasta / f"{nome}.wav", ouvido["tempos"], limpar(falado(esperado)).split(), k).items():
                soundfile.write(pasta / f"{nome}_{defeito}.wav", onda, hz)
                conferir(f"{nome}_{defeito}", defeito, esperado)
            k += 1
    for tipo, (certos, total) in notas.items():
        print(f"{tipo}: {certos} de {total} {'aprovadas' if tipo == 'certo' else 'barradas'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
