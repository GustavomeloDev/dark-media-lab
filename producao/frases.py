"""Divisão da narração em frases. A soma das partes é sempre igual ao texto original."""
import re

# Fim de frase: . ! ? … (um ou mais), aspas ou parênteses que fecham, e espaço. Assim "2,5", "3.000" e "1:17"
# nunca são divididos: não há espaço depois do sinal. Linha em branco também separa.
_FIM = re.compile(r"""[.!?…]+["'”’»)\]]*\s+|[^\S\n]*\n[^\S\n]*\n\s*""")
_ABREVIACOES = frozenset("""dr dra drs sr sra srs srta prof profa pe st sto sta rev exmo exma pág págs pag p pp cap caps
v vv vs vol ed art fig séc av n nº núm tel ex obs aprox máx mín gen cel ten sgt eng arq adv a.c d.c""".split())
_SO_ANTES_DE_MINUSCULA = frozenset(["etc", "cia", "ltda", "jr"])


def _termina(antes: str, sinal: str, depois: str) -> bool:
    """`antes` vai do início da frase até o sinal, sem ele."""
    proximo = next((c for c in depois if c.isalnum()), "")
    if proximo.islower():
        return False  # “E então... nada.” · “Por quê? — perguntou ele.”
    if sinal.strip() != ".":
        return True
    palavra = re.split(r"[\s(\[“\"'‘«—–-]", antes[-40:])[-1]
    if palavra.lower() in _ABREVIACOES or (len(palavra) == 1 and palavra.isupper()):
        return False  # “Dr. Silva” · “J. R. Tolkien”
    if palavra.lower() in _SO_ANTES_DE_MINUSCULA:
        return proximo.isupper()
    return not antes[-40:].strip().isdecimal()  # “1. O sal” é item de lista; “Foi em 1998. Depois” termina


def dividir(texto: str) -> list[str]:
    """Partes com os espaços originais: "".join(dividir(t)) == t. Use `falada` para o texto a narrar."""
    partes, inicio = [], 0
    for m in _FIM.finditer(texto):
        antes, sinal, depois = texto[inicio:m.start()], m[0], texto[m.end():]
        if "\n" in sinal and not sinal.strip():
            fim = True
        else:
            fim = _termina(antes, sinal, depois)
        # Parte sem letra nem número (ex.: “...”) não vira frase: fica com a vizinha.
        if fim and _tem_fala(antes) and _tem_fala(depois):
            partes.append(texto[inicio:m.end()])
            inicio = m.end()
    if inicio < len(texto):
        partes.append(texto[inicio:])
    return partes


def _tem_fala(texto: str) -> bool:
    return any(c.isalnum() for c in texto)


def falada(parte: str) -> str:
    return " ".join(parte.split())
