"""Processo filho: executa uma etapa. Uso interno: python -m producao.etapa <tarefa.json>"""
import errno
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

from producao import midia
from producao.arquivos import Itens, Pasta
from producao.geradores import carregar
from producao.processos import SAIDA_DISCO, SAIDA_MEMORIA, morrer_com_o_pai


def _itens(etapa: str, tarefa: dict, itens: Itens, gerador) -> None:
    """Cada item é guardado assim que fica pronto: uma interrupção perde só o que estava em andamento."""
    for n, t in enumerate(tarefa["itens"]):
        if n and time.time() >= tarefa.get("parar_em", math.inf):
            return  # acabou o tempo do bloco; o primeiro item sempre é feito, para todo bloco avançar
        if etapa == "narracao":
            dados = gerador.narrar(t["texto"], t["semente"])
            itens.guardar("frase", t["chave"], dados, {"duracao_s": midia.conferir_wav(dados)})
        elif etapa == "conferencia":
            r = gerador.conferir(itens.arquivo("frase", t["audio"]), t["texto"])
            itens.guardar("conferencia", t["chave"], None, {
                "aprovada": bool(r["aprovada"]), "nota": float(r["nota"]), "ouvido": str(r["ouvido"]),
                "motivo": str(r["motivo"]), "palavras": [[float(i), float(f)] for i, f in r["palavras"]]})
        else:
            dados = gerador.imaginar(t["prompt"], t["semente"])
            midia.conferir_png(dados)
            itens.guardar("rascunho" if etapa == "rascunho" else "imagem", t["chave"], dados, {"avisos": gerador.avisos_da_imagem(t["prompt"])})
        print(f"{etapa} {t['chave'][:12]} ok", flush=True)


def executar(tarefa: dict) -> None:
    pasta = Pasta(Path(tarefa["pasta"]))
    gerador = carregar(tarefa["gerador"])
    gerador.preparar(tarefa["etapa"], tarefa["processos"])
    if tarefa["etapa"] == "montagem":
        destino = Path(tarefa["destino"])
        plano = gerador.montar(tarefa["plano"], destino)
        midia.conferir_video(destino, **gerador.FORMATO, quadros=plano["quadros"])
        Path(tarefa["resultado"]).write_text(json.dumps(plano), encoding="utf-8")
    else:
        _itens(tarefa["etapa"], tarefa, Itens(pasta), gerador)


def main() -> int:
    morrer_com_o_pai()
    tarefa = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if os.getppid() != tarefa["pai"]:
        return 1  # a fila acabou antes de eu começar
    try:  # se faltar memória no computador, o Linux encerra esta etapa, e não a fila
        Path("/proc/self/oom_score_adj").write_text("1000", encoding="ascii")
    except OSError:
        pass
    try:
        executar(tarefa)
        return 0
    except MemoryError:
        return SAIDA_MEMORIA
    except OSError as e:
        traceback.print_exc()
        return SAIDA_DISCO if e.errno in (errno.ENOSPC, errno.EDQUOT) else 1
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    codigo = main()
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except OSError:
        pass
    os._exit(codigo)  # com o disco cheio, a saída normal do Python trocaria o código
