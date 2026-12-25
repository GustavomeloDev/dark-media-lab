"""Geradores de voz, conferência, imagem e montagem. Cada um é um módulo com a mesma interface (ver falso.py)."""
import importlib

ETAPAS = ("narracao", "conferencia", "imagem", "montagem")
DISPONIVEIS = {"falso": ETAPAS, "real": ("narracao", "conferencia")}


def carregar(nome: str):
    if nome not in DISPONIVEIS:
        raise ValueError(f"gerador desconhecido: {nome}")
    return importlib.import_module(f"producao.geradores.{nome}")


def escolher(texto: str) -> dict[str, str]:
    """O gerador de cada etapa. “real” usa o real onde ele já existe e o falso no resto; também dá para escolher
    etapa por etapa: “narracao=real,conferencia=real”."""
    if texto in DISPONIVEIS:
        return {e: texto if e in DISPONIVEIS[texto] else "falso" for e in ETAPAS}
    escolha = dict.fromkeys(ETAPAS, "falso")
    for parte in texto.split(","):
        etapa, _, nome = parte.partition("=")
        if etapa not in ETAPAS or nome not in DISPONIVEIS:
            raise ValueError(f"gerador inválido: “{parte}”. Use falso, real ou etapa=gerador ({', '.join(ETAPAS)})")
        if etapa not in DISPONIVEIS[nome]:
            raise ValueError(f"ainda não existe gerador {nome} para {etapa}")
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
    return f"AINDA FALSO neste vídeo: {', '.join(nomes[e] for e in falsas)}. Não é para publicar." if falsas else None


def verificar(escolha: dict[str, str]) -> None:
    """Antes de começar: ErroProducao, com o que fazer, se faltar biblioteca ou modelo."""
    for nome in set(escolha.values()):
        carregar(nome).verificar([e for e in ETAPAS if escolha[e] == nome])
