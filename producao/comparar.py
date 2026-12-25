"""Regras da conferência da fala, sem os modelos: o que perguntar aos ouvintes e como decidir.

Dois ouvintes: o Whisper escreve as palavras que ouviu, sem conhecer o roteiro; o wav2vec2 dá, para cada instante, a
chance de cada letra. Com essas chances dá para perguntar se o som é explicado melhor pelo roteiro ou pelo roteiro com
uma troca pequena (sal/sol, sessenta/setenta, uma palavra a menos, uma repetida)."""
import re

from producao.leitura import falado, limpar

_MESMA_FALA = {"têm": "tem", "pra": "para", "pro": "para o", "catorze": "quatorze", "pras": "para as", "pros": "para os",
               "tá": "está"}


def palavras(texto: str) -> list[str]:
    """Para comparar o que foi ouvido com o roteiro: números por extenso, e grafias da mesma fala igualadas."""
    texto = re.sub(r"(\d)\s*%(?=\s*(?:a|e|ou|até)\s+\d)", r"\1", texto)  # “45% a 60%” é o mesmo que “45 a 60%”
    ditas = " ".join(_MESMA_FALA.get(p, p) for p in limpar(falado(texto)).split()).split()
    return [_final_atono(p) for p in ditas]


def _final_atono(p: str) -> str:
    """“rio” e “riu”, “se” e “si”: a vogal final átona soa igual, e o Whisper escolhe uma das grafias."""
    m = re.fullmatch(r"(\w+)([oe])(s?)", p)
    return m[1] + {"o": "u", "e": "i"}[m[2]] + m[3] if m else p


# ---- trocas pequenas
_VOGAIS = ("aáàâã", "eéê", "ií", "oóôõ", "uú")
_CONSOANTES = ("fv", "pb", "td", "cg", "sz", "mn", "lr", "fp", "tc", "bv", "mb", "gd", "pt", "pc")
_NUMEROS = ("um uma dois duas três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete "
            "dezoito dezenove", "vinte trinta quarenta cinquenta sessenta setenta oitenta noventa",
            "cem cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos",
            "duzentas trezentas quatrocentas quinhentas seiscentas setecentas oitocentas novecentas")
_NUMEROS = tuple(tuple(g.split()) for g in _NUMEROS)


_FRACAS = {"u": "o", "o": "u", "i": "e", "e": "i"}


def _depois_da_tonica(p: str) -> int:
    """Onde começam as vogais fracas, depois da sílaba com acento. Na dúvida, no fim da palavra: nenhuma é fraca.

    “vírgula”: a partir do “u”. “evapora”: do “a” final. “energia” e “sal”: nenhuma."""
    grupos = [(m.start(), m.end()) for m in re.finditer(r"[aáàâãeéêiíoóôõuú]+", p)]
    marcas = [m.start() for m in re.finditer(r"[áéíóúâêô]", p)] or [m.start() for m in re.finditer(r"[ãõ]", p)]
    if marcas:
        tonica = marcas[0]
    elif len(grupos) > 1 and re.search(r"([aeo]s?|[ae]m|ens)$", p):
        inicio, fim = grupos[-1]
        if fim - inicio > 1 and not re.search(r"[qg]u[ei]s?$|[qg]u[ei](m|ns)$", p):
            return len(p)  # “energia”, “rio”: sem acento escrito, a força está neste encontro de vogais
        tonica = grupos[-2][0]
    else:
        return len(p)
    # Vogal colada na tônica pode ser da mesma sílaba (“céu”): só valem as que vêm depois de uma consoante.
    return next((fim for inicio, fim in grupos if inicio <= tonica < fim), len(p))


def _parecidas(p: str) -> set[str]:
    saida, fracas = set(), _depois_da_tonica(p)
    for i, letra in enumerate(p):
        if any(letra in g for g in _VOGAIS):
            for grupo in _VOGAIS:
                if letra in grupo:
                    continue
                for nova in (grupo[:2] if grupo[0] in "eo" else grupo[0]):
                    if i >= fracas and _FRACAS.get(letra) == nova:
                        continue  # “vírgula” e “vírgola” soam quase iguais
                    if _final_atono(p[:i] + nova + p[i + 1:]) != _final_atono(p):
                        saida.add(p[:i] + nova + p[i + 1:])
            if letra in "éêóô":  # avó/avô
                saida.add(p[:i] + "êéôó"["éêóô".index(letra)] + p[i + 1:])
        elif i == 0:  # no meio da palavra, trocar a consoante quase nunca forma outra
            saida |= {par.replace(letra, "") + p[1:] for par in _CONSOANTES if letra in par}
    return saida


def trocas(dito: list[str]) -> list[tuple[str, int, str, list[str]]]:
    """(tipo, posição, o que mudou, frase trocada) para cada troca pequena da frase."""
    saida = []
    for i, p in enumerate(dito):
        antes, depois = dito[:i], dito[i + 1:]
        numeros = {n for g in _NUMEROS if p in g for n in g} - {p}
        saida += [("numero", i, n, [*antes, n, *depois]) for n in sorted(numeros)]
        saida += [("letra", i, v, [*antes, v, *depois]) for v in sorted(_parecidas(p) - numeros)]
        saida.append(("repetida", i, f"{p} {p}", [*antes, p, p, *depois]))
        if len(dito) > 1:
            saida.append(("falta", i, "", [*antes, *depois]))
    ultima = dito[-1]
    for n in range(1, len(ultima) - 1):
        saida.append(("cortada", len(dito) - 1, ultima[:-n], [*dito[:-1], ultima[:-n]]))
    return saida


# ---- decisão
VERSAO = 2  # aumente ao mudar qualquer regra daqui, de leitura.py ou de ouvintes.py: a conferência é refeita
# Limites escolhidos só com o conjunto de ajuste e depois medidos em outro: docs/CONFERENCIA.md.
DESEMPATE_ATE = 14.0  # se o som preferir a troca por mais do que isto, não há dúvida a desempatar
RECORTE_MINIMO = 5.0  # com a palavra ouvida sozinha, o roteiro tem que ganhar com folga
QUASE = 10.0  # o som da frase preferiu o roteiro só por isto ou menos: a palavra sozinha também é ouvida...
RECORTE_CONTRA = -5.0  # ...e reprova se preferir a troca com folga. Sem isto, 4 de 50 trocas dependiam só do Whisper
FOLGAS = (0.04, 0.1)  # segundos em volta da palavra recortada; as duas medidas têm que concordar
LIMITE = {"letra": 0.0, "numero": 0.0, "repetida": 0.0, "falta": -3.0, "cortada": -4.0}
LIMITE_CRASE = -20.0  # “renova a água”, “vinte e um”: na fala normal, a vogal igual à vizinha some
SOBRA_MAX_S = 0.3
FINAL_ALTO = 0.1  # volume dos últimos 30 ms comparado ao da fala: uma frase inteira termina em silêncio
_NOME = {"letra": "parece “{troca}” no lugar de “{palavra}”", "numero": "parece “{troca}” no lugar de “{palavra}”",
         "repetida": "parece ter repetido “{palavra}”", "falta": "parece faltar “{palavra}”",
         "cortada": "“{palavra}” parece cortada no fim"}


def ouvir_sozinha(duvida: dict) -> bool:
    """O som da frase não decide esta troca: vale ouvir só a palavra. Em “sem”, a vogal nasal sozinha soa como “sim”."""
    return (duvida["tipo"] in ("letra", "numero") and -DESEMPATE_ATE <= duvida["margem"] < QUASE
            and (duvida["margem"] < 0 or (duvida["palavra"], duvida["troca"]) != ("sem", "sim")))


def _limite(d: dict, dito: list[str]) -> float:
    i, p = d["posicao"], d["palavra"]
    if d["tipo"] == "falta" and p in ("a", "e", "o", "é", "à"):
        vizinhas = (dito[i - 1][-1] if i else "") + (dito[i + 1][0] if i + 1 < len(dito) else "")
        if any(p in g and v in g for g in _VOGAIS for v in vizinhas):
            return LIMITE_CRASE
    return LIMITE[d["tipo"]]


def decidir(texto: str, ouvido: dict) -> dict:
    """{"aprovada", "nota", "motivo"}. Na dúvida, reprova: outra tentativa custa menos que um erro publicado."""
    motivos, esperado, escutado = [], palavras(texto), palavras(ouvido["ouvido"])
    nota = min([20.0, *(d["margem"] for d in ouvido["duvidas"])])
    if esperado != escutado:
        motivos.append(f"o Whisper ouviu “{ouvido['ouvido'].strip()}”")
        nota -= 20
    vistas, dito = set(), limpar(texto).split()
    for d in ouvido["duvidas"]:
        sozinha = d.get("recortes") if ouvir_sozinha(d) else None
        if d["margem"] >= _limite(d, dito):
            if not sozinha or max(sozinha) > RECORTE_CONTRA:
                continue
            nota -= 5
        elif sozinha and min(sozinha) >= RECORTE_MINIMO:
            continue  # alarme falso: no meio da frase havia dúvida, mas a palavra sozinha é a do roteiro
        if d["posicao"] in vistas:
            continue
        vistas.add(d["posicao"])
        motivos.append("o som " + _NOME[d["tipo"]].format(**d))
    if ouvido["sobra_s"] > SOBRA_MAX_S:
        motivos.append(f"há {ouvido['sobra_s']:.1f} s de som depois da última palavra".replace(".", ","))
        nota -= 5
    if ouvido["volume_final"] > FINAL_ALTO:
        motivos.append("o áudio acaba com a voz ainda alta, talvez com o final cortado")
        nota -= 5
    return {"aprovada": not motivos, "nota": round(nota, 2), "motivo": "; ".join(motivos)}
