"""Divisão da narração em frases. A soma das partes é sempre igual ao texto original."""
import re

from producao.pedido import Pedido

# Fim de frase: . ! ? … (um ou mais), aspas ou parênteses que fecham, e espaço. Assim "2,5", "3.000" e "1:17"
# nunca são divididos: não há espaço depois do sinal. Linha em branco também separa.
# Tempo linear: cada sequência de sinais ou de espaços só é tentada a partir do começo dela (?<!) e sem voltar (++).
_FIM = re.compile(r"""(?<![.!?…])[.!?…]++["'”’»)\]]*+\s++|(?<![^\S\n])[^\S\n]*+\n[^\S\n]*+\n\s*+""")
_VIZINHANCA = 40  # quanto olhar para trás em busca de abreviação ou número
_ABREVIACOES = frozenset("""dr dra drs sr sra srs srta prof profa pe st sto sta rev exmo exma pág págs pag p pp cap caps
v vv vs vol ed art fig séc av n nº núm tel ex obs aprox máx mín gen cel ten sgt eng arq adv a.c d.c""".split())
_SO_ANTES_DE_MINUSCULA = frozenset(["etc", "cia", "ltda", "jr"])


def _termina(antes: str, sinal: str, proximo: str) -> bool:
    """`antes` é o fim da frase, sem o sinal; `proximo`, a primeira letra ou número depois dele."""
    if proximo.islower():
        return False  # “E então... nada.” · “Por quê? — perguntou ele.”
    if sinal.strip() != ".":
        return True
    palavra = re.split(r"[\s(\[“\"'‘«—–-]", antes)[-1]
    if palavra.lower() in _ABREVIACOES or (len(palavra) == 1 and palavra.isupper()):
        return False  # “Dr. Silva” · “J. R. Tolkien”
    if palavra.lower() in _SO_ANTES_DE_MINUSCULA:
        return proximo.isupper()
    return not antes.strip().isdecimal()  # “1. O sal” é item de lista; “Foi em 1998. Depois” termina


def dividir(texto: str) -> list[str]:
    """Partes com os espaços originais: "".join(dividir(t)) == t. Use `falada` para o texto a narrar.

    Percorre o texto uma vez só, sem copiar o que falta: roda na fila, onde não há tempo máximo."""
    def fala(i: int) -> int:
        """Posição da primeira letra ou número a partir de i."""
        while i < len(texto) and not texto[i].isalnum():
            i += 1
        return i

    partes, inicio, primeira = [], 0, fala(0)
    proxima = primeira
    for m in _FIM.finditer(texto):
        proxima = fala(max(proxima, m.end()))
        # Parte sem letra nem número (ex.: “...”) não vira frase: fica com a vizinha.
        if primeira >= m.start() or proxima == len(texto):
            continue
        linha_em_branco = not m[0].strip()
        if linha_em_branco or _termina(texto[max(inicio, m.start() - _VIZINHANCA):m.start()], m[0], texto[proxima]):
            partes.append(texto[inicio:m.end()])
            inicio, primeira = m.end(), proxima
    if inicio < len(texto):
        partes.append(texto[inicio:])
    return partes


def falada(parte: str) -> str:
    return " ".join(parte.split())


def frases_do_pedido(pedido: Pedido) -> list[tuple[str, int]]:
    return [(falada(parte), i) for i, cena in enumerate(pedido.cenas) for parte in dividir(cena.narracao)]
