"""Qual pedido vale quando há mais de um do mesmo roteiro na pasta."""
from collections import defaultdict

from producao.pedido import Pedido

CONFLITO = "Há mais de um pedido deste roteiro na pasta"  # começo fixo: é por ele que o relatório é atualizado


def comparar(pedidos: list[Pedido]) -> tuple[dict[str, str], dict[str, str]]:
    """({integridade: arquivo mais novo}, {integridade: aviso}), para os substituídos e para os sem desempate.

    Só a data de aprovação decide. Sem data em algum deles, nenhum é descartado."""
    grupos, substituidos, conflitos = defaultdict(dict), {}, {}
    for p in pedidos:
        grupos[p.id].setdefault(p.integridade, p)  # cópias do mesmo pedido contam uma vez
    for grupo in (list(g.values()) for g in grupos.values()):
        datas = [p.aprovado_em for p in grupo]
        ultima = None if None in datas else max(datas)  # AAAA-MM-DDTHH:MM:SSZ: a ordem do texto é a do tempo
        atuais = [p for p in grupo if ultima is None or p.aprovado_em == ultima]
        for p in grupo:
            if p not in atuais:
                substituidos[p.integridade] = " e ".join(a.arquivo for a in atuais)
            elif len(atuais) > 1:
                outros = ", ".join(a.arquivo for a in atuais if a is not p)
                conflitos[p.integridade] = (f"{CONFLITO}, e a data de aprovação não mostra qual é o atual (outro: {outros}). "
                                            "Confira qual vale e retire o que não vale.")
    return substituidos, conflitos
