"""O que cerca o gerador de imagem, sem o modelo: divisão do prompt, imagem lisa e avisos."""
import io
import random

import pytest
from PIL import Image

from producao.arquivos import Pasta
from producao.fila import Escolhas, Producao, imagens_do_pedido
from producao.geradores import imagens
from producao.midia import MidiaInvalida
from producao.pedido import ler_pedido

from .apoio import gravar, novo_pedido


def contar(texto):  # um token a cada 4 letras, mais a pontuação
    return sum((len(p) + 3) // 4 + p.endswith((",", ".")) for p in texto.split())


@pytest.mark.parametrize("prompt", ["a calm sea", "", "one, two, three, " * 40, "palavra " * 200, "x" * 900 + " fim",
                                    "Young woman yawning widely inside a crowded subway car, " * 6])
def test_long_prompt_is_split_and_nothing_is_lost(prompt):
    partes = imagens.blocos(prompt, contar, 75)
    assert "".join("".join(partes).split()) == "".join(prompt.split())
    assert all(contar(p) <= 75 for p in partes)
    assert bool(imagens.aviso_de_blocos(partes)) == (len(partes) > 1) == (contar(prompt) > 75)


def test_split_prefers_a_comma_and_the_warning_says_what_comes_later():
    partes = imagens.blocos("um dois três, quatro cinco seis sete", lambda t: len(t.split()), 4)
    assert partes == ["um dois três,", "quatro cinco seis sete"]
    [aviso] = imagens.aviso_de_blocos(partes)
    assert "2 partes" in aviso and "Nada foi cortado" in aviso and "quatro cinco seis sete" in aviso


def ruido(forca):
    r = random.Random(1)
    im = Image.new("RGB", (96, 168))
    im.putdata([tuple(max(0, min(255, 90 + r.randint(-forca, forca))) for _ in range(3)) for _ in range(96 * 168)])
    return im


def test_blank_image_is_noticed():
    for cor in ("black", "white", (120, 60, 30)):
        assert imagens.lisa(Image.new("RGB", (768, 1344), cor))
    assert imagens.lisa(ruido(3)) and not imagens.lisa(ruido(60))
    noite = Image.new("RGB", (768, 1344), (8, 8, 14))
    noite.paste((60, 60, 70), (300, 500, 500, 900))
    assert not imagens.lisa(noite)  # escura, mas com assunto


def test_blank_image_gets_another_chance_and_then_fails():
    vistas = []

    def pintar(prompt, semente):
        vistas.append(semente)
        return boas.pop(0)
    boas = [Image.new("RGB", (96, 168)), ruido(60)]
    dados = imagens.png(pintar, "a calm sea", 7)
    assert vistas == [7, 8] and Image.open(io.BytesIO(dados)).size == (96, 168)
    boas = [Image.new("RGB", (96, 168))] * 2
    with pytest.raises(MidiaInvalida, match="vazia ou de uma cor só.*a calm sea"):
        imagens.png(pintar, "a calm sea", 7)


def test_prompt_warning_is_repeated_when_the_image_is_reused(tmp_path):
    gravar(tmp_path, novo_pedido())
    caminho = tmp_path / "pedido-1.json"
    pasta = Pasta(tmp_path)
    pasta.preparar()
    for _ in range(2):
        p = Producao(pasta, -1, ler_pedido(caminho), caminho, None, "falso")
        p._processo = lambda etapa, tarefas, quantos, p=p: [
            p._etapa(etapa), *(p.itens.guardar("imagem", t["chave"], b"x", {"avisos": ["lido em 2 partes"]}) for t in tarefas[0]["itens"])]
        p._ilustrar(Escolhas(pasta, 1).itens("imagem", imagens_do_pedido(p.pedido)))
        assert p.rel["avisos"][-2:] == ["Cena 1: lido em 2 partes", "Cena 2: lido em 2 partes"]
    assert p.etapas["imagem"]["reaproveitados"] == 2 and p.etapas["imagem"]["novos"] == 0
