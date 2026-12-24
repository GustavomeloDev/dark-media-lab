import json
import random
import subprocess
import sys

import pytest

from producao.frases import dividir, falada

from .apoio import RAIZ


@pytest.mark.parametrize("partes", [
    ["São 2,5 litros. ", "Fim."], ["São 3.000 anos. ", "Fim."], ["Custa R$ 1.234,56. ", "Só isso."],
    ["O Dr. Silva chegou. ", "A Dra. Ana saiu."], ["Veja a pág. 12 e o v. 17. ", "Certo?"],
    ["J. R. Tolkien escreveu. ", "Depois parou."], ["Em 586 a.C. Jerusalém caiu. ", "Foi assim."],
    ["E então... nada. ", "Silêncio."], ["E então… nada."], ["Acabou... ", "Ou não?"], ["Acabou… ", "Ou não?"],
    ["Sério?! ", "Sim!"], ["Quê?!?! ", "Não!!! ", "Pare."], ["Frase sem ponto final"], ["Uma frase. ", "Outra sem ponto"],
    ["Ele disse: “Venha.” ", "E foi."], ["(Era tarde.) ", "Ninguém viu."], ["“Por quê?” perguntou ela. ", "Silêncio."],
    ["— Por quê? — perguntou ela. ", "— Porque sim."], ["Leia Jonas 1:17. ", "Leia tudo."],
    ["Foi em 1998. ", "Depois mudou."], ["1. O sal. ", "2. O sol."], ["Sal, peixe etc. e pronto. ", "Fim."],
    ["Sal, peixe etc. ", "Depois veio o sol."], ["Fim. ", "... Agora sim."], ["... ", "Começo. "],
    ["Uma linha\ne outra juntas. ", "Fim."], ["Sem ponto\n\n", "Outro parágrafo"], ["  Espaço antes.  ", "E depois.  "],
    ["Só emoji 👇. ", "Fim."], ["São 118 mg/L. ", "Água a 34 °C. ", "Fim."], ["O sal segue viagem. ", "E o sal segue viagem."],
])
def test_split(partes):
    if partes[0] == "... ":  # pontuação sozinha fica com a frase vizinha
        partes = ["... Começo. "]
    assert dividir("".join(partes)) == partes


def test_sum_is_always_the_original_text():
    sorteio = random.Random(7)
    pecas = ["a", "Dr", "etc", "É", "2", ",", ".", "...", "…", "?", "!", " ", "  ", "\n", "\n\n", "”", "“", ")", "—", "👇", "\u00a0"]
    for _ in range(20_000):
        texto = "".join(sorteio.choices(pecas, k=sorteio.randint(0, 14)))
        partes = dividir(texto)
        assert "".join(partes) == texto
        if any(c.isalnum() for c in texto):
            assert all(any(c.isalnum() for c in falada(p)) for p in partes), repr(texto)


def test_spoken_text_has_single_spaces():
    assert falada("  Uma\n  frase.\u00a0 ") == "Uma frase."


N = 255_000  # perto do limite de 256 KB do pedido


@pytest.mark.parametrize("texto,partes", [
    ("a" + " " * N + "b", 1), ("a" + "." * N + "b", 1), ("a" + "." * N + " B", 2), ("a" + ". " * (N // 2) + "b", 1),
    (". " * (N // 2) + "b", 1), ("a" + "\n" * N + "b", 2), ("a" + ("\n" + " " * 500) * (N // 501) + "b", 2),
    ("a." + "”" * N + "b", 1), ("a" + ".”" * (N // 2) + "b", 1), ("Dr. " * (N // 4), 1), ("Oi. " * (N // 4), N // 4),
    ("1" * N + ". A", 1), ("x? a " * (N // 5), 1),
], ids=["espaços", "pontos", "pontos e fim", "ponto espaço", "só ponto espaço", "linhas", "linhas e espaços", "aspas",
        "ponto aspas", "abreviações", "frases", "dígitos", "minúsculas"])
def test_time_is_linear_near_the_size_limit(texto, partes):
    # Em outro processo, com tempo máximo: leva centésimos, e uma versão quadrática levaria minutos.
    codigo = ("import sys, json; from producao.frases import dividir\n"
              "json.dump(dividir(sys.stdin.buffer.read().decode('utf-8')), sys.stdout)")
    r = subprocess.run([sys.executable, "-c", codigo], input=texto.encode("utf-8"), capture_output=True, cwd=RAIZ, timeout=5)
    saida = json.loads(r.stdout)
    assert "".join(saida) == texto and len(saida) == partes
