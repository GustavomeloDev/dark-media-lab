"""Geradores de voz, conferência, imagem e montagem. Cada um é um módulo com a mesma interface (ver falso.py)."""
import importlib

DISPONIVEIS = ("falso",)


def carregar(nome: str):
    if nome not in DISPONIVEIS:
        raise ValueError(f"gerador desconhecido: {nome}")
    return importlib.import_module(f"producao.geradores.{nome}")
