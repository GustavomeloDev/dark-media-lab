"""Geradores de voz, conferência, imagem e montagem. Cada um é um módulo com a mesma interface (ver falso.py)."""
import importlib

ETAPAS = ("narracao", "conferencia", "imagem", "montagem")
DISPONIVEIS = ("falso", "real")


def carregar(nome: str):
    if nome not in DISPONIVEIS:
        raise ValueError(f"gerador desconhecido: {nome}")
    return importlib.import_module(f"producao.geradores.{nome}")


def escolher(texto: str) -> dict[str, str]:
    """O gerador de cada etapa: um só para todas ou etapa por etapa, como “narracao=real,conferencia=real”. O que
    não for citado fica com o falso."""
    if texto in DISPONIVEIS:
        return dict.fromkeys(ETAPAS, texto)
    escolha = dict.fromkeys(ETAPAS, "falso")
    for parte in texto.split(","):
        etapa, _, nome = parte.partition("=")
        if etapa not in ETAPAS or nome not in DISPONIVEIS:
            raise ValueError(f"gerador inválido: “{parte}”. Use falso, real ou etapa=gerador ({', '.join(ETAPAS)})")
        escolha[etapa] = nome
    return escolha


def descrever(escolha: dict[str, str]) -> str:
    """O texto mais curto que `escolher` lê de volta como a mesma escolha."""
    for nome in DISPONIVEIS:
        if escolha == escolher(nome):
            return nome
    return ",".join(f"{e}={n}" for e, n in escolha.items() if n != "falso")


def aviso(escolha: dict[str, str]) -> str | None:
    falsas = [e for e in ETAPAS if escolha[e] == "falso"]
    if len(falsas) == len(ETAPAS):
        return carregar("falso").AVISO
    nomes = {"narracao": "voz (tons no lugar da fala)", "conferencia": "conferência (não ouviu nada)",
             "imagem": "imagens (cores no lugar das cenas)", "montagem": "montagem (sem título nem legenda)"}
    return f"FALSO neste vídeo: {', '.join(nomes[e] for e in falsas)}. Não é para publicar." if falsas else None


def verificar(escolha: dict[str, str]) -> None:
    """Antes de começar: ErroProducao, com o que fazer, se faltar biblioteca ou modelo."""
    for nome in set(escolha.values()):
        carregar(nome).verificar([e for e in ETAPAS if escolha[e] == nome])
