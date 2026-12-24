"""Relatório de cada pedido e resumo da fila, em texto e em JSON."""
import json
import os
import shlex
from datetime import datetime, timezone
from pathlib import Path

from producao.arquivos import Pasta, arquivo_comum
from producao.atual import CONFLITO
from producao.pedido import Pedido

SITUACOES = {"pronto": "PRONTO", "revisar": "REVISAR", "falha": "FALHA", "invalido": "INVÁLIDO", "repetido": "REPETIDO",
             "substituido": "SUBSTITUÍDO"}
DURACAO_MAX_S = 90
RAIZ = Path(__file__).resolve().parents[1]


def agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def tempo(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}".replace(".", ",")


def comando_refazer(caminho: Path) -> str:
    """Pronto para colar no bash, a partir da raiz do repositório."""
    try:
        alvo = os.fsencode(caminho.relative_to(RAIZ))
        alvo = b"./" + alvo if alvo.startswith(b"-") else alvo
    except ValueError:
        alvo = os.fsencode(caminho)
    try:
        texto = alvo.decode("utf-8")
    except UnicodeDecodeError:
        texto = "\n"
    if texto.isprintable():
        colavel = shlex.quote(texto)
    else:  # quebra de linha ou byte fora do UTF-8 no nome: escrito por código, sem mudar o arquivo apontado
        colavel = "$'" + "".join(chr(b) if 32 <= b < 127 and b not in b"\\'" else f"\\x{b:02x}" for b in alvo) + "'"
    return f"python -m producao refazer {colavel}"


def novo(pedido: Pedido, gerador: str, avisos: list[str]) -> dict:
    return {"tipo": "dml-relatorio-producao", "versao": 1, "situacao": None, "erro": None,
            "pedido": {"arquivo": pedido.arquivo, "id": pedido.id, "titulo": pedido.titulo,
                       "aprovado_em": pedido.aprovado_em, "integridade": pedido.integridade},
            "gerador": gerador, "inicio": agora(), "fim": None, "segundos": None, "video": None,
            "etapas": [], "frases": [], "cenas": [], "pendencias": [], "avisos": avisos}


def concluir(rel: dict, nome: str, sha: str, tempos: dict, frases: list, imagens: dict, novos: set, pedido: Pedido,
             comando: str) -> None:
    rel["video"] = {"arquivo": f"{nome}.mp4", "sha256": sha, "duracao_s": tempos["duracao_s"]}
    for f, (inicio, fim) in zip(frases, tempos["frases"], strict=True):
        linha = {"frase": f["frase"], "cena": f["cena"] + 1, "inicio_s": inicio, "fim_s": fim, "texto": f["texto"],
                 "versao": f["versao"], "tentativas": f["tentativas"], "tentativa_usada": f["tentativa"],
                 "aprovada": f["aprovada"], "reaproveitada": f["reaproveitada"]}
        rel["frases"].append(linha)
        if not f["aprovada"]:
            rel["pendencias"].append({"frase": f["frase"], "cena": f["cena"] + 1, "inicio_s": inicio, "fim_s": fim,
                                      "texto": f["texto"], "ouvido": f["ouvido"],
                                      "motivo": f"reprovada nas {f['tentativas']} tentativas; usada a de melhor nota",
                                      "refazer": f"{comando} --frase {f['frase']}"})
    for i in range(len(pedido.cenas)):
        img = imagens.get(i)
        rel["cenas"].append({"cena": i + 1, "inicio_s": tempos["cenas"][i], "imagem": bool(img),
                             "versao": img["versao"] if img else None,
                             "reaproveitada": img["chave"] not in novos if img else None})
    if tempos["duracao_s"] > DURACAO_MAX_S:
        rel["avisos"].append(f"O vídeo tem {tempo(tempos['duracao_s'])}, acima dos {DURACAO_MAX_S} s previstos.")
    rel["situacao"] = "revisar" if rel["pendencias"] else "pronto"


def atualizar(rel: dict, arquivo: str, conflito: str | None, comando: str) -> dict:
    """O mesmo relatório, com o que pode ter mudado na pasta desde que o vídeo foi feito."""
    return {**rel, "pedido": {**rel["pedido"], "arquivo": arquivo},
            "avisos": [*filter(None, [conflito]), *(a for a in rel["avisos"] if not a.startswith(CONFLITO))],
            "pendencias": [{**q, "refazer": f"{comando} --frase {q['frase']}"} for q in rel["pendencias"]]}


def _uma_linha(texto: str) -> str:
    return " ".join(texto.split())


def texto(rel: dict) -> str:
    p, v = rel["pedido"], rel["video"]
    t = [f"{SITUACOES[rel['situacao']]}: {_uma_linha(p['titulo'])}", "",
         f"Pedido:   {p['arquivo']} (roteiro {p['id']}, aprovado em {p['aprovado_em'] or 'data não informada'})"]
    if v:
        t.append(f"Vídeo:    {v['arquivo']}, {tempo(v['duracao_s'])}")
    if rel["erro"]:
        t.append(f"Erro:     {rel['erro']}")
    t += [f"Gerador:  {rel['gerador']}", f"Execução: {rel['inicio']} a {rel['fim']}, {tempo(rel['segundos'])} no total"]
    if rel["pendencias"]:
        t += ["", "PENDÊNCIAS: ouça estes trechos antes de publicar"]
        for q in rel["pendencias"]:
            t += [f"- Frase {q['frase']}, de {tempo(q['inicio_s'])} a {tempo(q['fim_s'])}: “{q['texto']}”",
                  f"    ouvido: “{q['ouvido']}” · {q['motivo']}", "    para refazer, na raiz do repositório:",
                  f"    {q['refazer']}"]
    if rel["avisos"]:
        t += ["", "AVISOS", *(f"- {a}" for a in rel["avisos"])]
    if rel["etapas"]:
        t += ["", "ETAPAS"]
        for e in rel["etapas"]:
            t.append(f"- {e['nome']}: {tempo(e['segundos'])}, {e['novos']} novo(s), {e['reaproveitados']} reaproveitado(s), "
                     f"{e['processos']} processo(s)")
            t += [f"    falhou uma vez: {f}" for f in e["falhas"]]
    if rel["frases"]:
        t += ["", "FRASES"]
        for f in rel["frases"]:
            extra = ["aprovada" if f["aprovada"] else "REVISAR", f"{f['tentativas']} tentativa(s)"]
            extra += [f"versão {f['versao']}"] if f["versao"] > 1 else []
            extra += ["reaproveitada"] if f["reaproveitada"] else []
            t += [f"{f['frase']:>3}. {tempo(f['inicio_s'])}  cena {f['cena']}  {f['texto']}", f"       {', '.join(extra)}"]
        t += ["", "IMAGENS"]
        for c in rel["cenas"]:
            extra = [f"versão {c['versao']}"] if (c["versao"] or 1) > 1 else []
            extra += ["reaproveitada" if c["reaproveitada"] else "nova"] if c["imagem"] else ["cartão, sem imagem"]
            t.append(f"  Cena {c['cena']}, a partir de {tempo(c['inicio_s'])}: {', '.join(extra)}")
    return "\n".join(t) + "\n"


def _json(valor) -> bytes:
    return (json.dumps(valor, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def gravar(pasta: Pasta, nome: str, rel: dict) -> None:
    pasta.gravar(pasta.saida / f"{nome}-relatorio.txt", texto(rel).encode("utf-8"))
    pasta.gravar(pasta.saida / f"{nome}-relatorio.json", _json(rel))


def ler(pasta: Pasta, nome: str) -> dict | None:
    """None se faltar um dos dois arquivos ou se eles não corresponderem."""
    try:
        base = pasta.saida / f"{nome}-relatorio"
        if not all(arquivo_comum(base.with_suffix(s)) for s in (".txt", ".json")):
            return None
        rel = json.loads(base.with_suffix(".json").read_bytes())
        return rel if base.with_suffix(".txt").read_bytes() == texto(rel).encode("utf-8") else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# ---- fila
def linha(x: dict) -> str:
    return f"{SITUACOES[x['situacao']]}: " + " · ".join(filter(None, [x["video"], x["detalhe"]]))


def gravar_resumo(pasta: Pasta, linhas: list[dict]) -> None:
    conta = {s: sum(x["situacao"] == s for x in linhas) for s in SITUACOES}
    t = [f"Fila atualizada em {agora()}", ", ".join(f"{n} {SITUACOES[s].lower()}" for s, n in conta.items() if n), ""]
    t += [f"{x['arquivo']}\n    {linha(x)}" for x in linhas]
    pasta.gravar(pasta.saida / "resumo.txt", ("\n".join(t) + "\n").encode("utf-8"))
    pasta.gravar(pasta.saida / "resumo.json", _json({"tipo": "dml-resumo-producao", "versao": 1, "pedidos": linhas}))


def ler_resumo(pasta: Pasta) -> list[dict]:
    try:
        linhas = json.loads((pasta.saida / "resumo.json").read_bytes())["pedidos"]
        return [x for x in linhas if set(x) == {"arquivo", "situacao", "video", "detalhe"} and x["situacao"] in SITUACOES]
    except (OSError, ValueError, KeyError, TypeError):
        return []
