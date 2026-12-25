"""As escolhas do diretor-visual, sem o modelo: plano, folhas, zoom e o caminho até a fila."""
import json

import pytest
from PIL import Image

from producao import direcao
from producao.arquivos import Pasta
from producao.pedido import ler_pedido

from .apoio import executar, gravar, novo_pedido, relatorio

PLANO = {"cenas": {"2": {"prompts": ["a boat", "an empty harbor at dawn"], "tela": "Outro título", "escolha": [2, 5]}}}


def plano(pasta, conteudo=PLANO):
    pasta.mkdir(exist_ok=True)
    caminho = pasta / "plano.json"
    caminho.write_text(json.dumps(conteudo, ensure_ascii=False), encoding="utf-8")
    return caminho


@pytest.fixture
def pintor(monkeypatch):
    feitas = []

    class Pintor:
        def __init__(self, pasta):
            pass

        def pintar(self, prompt, semente):
            feitas.append((prompt, semente, direcao.imagens.PASSOS))
            return Image.effect_noise((768, 1344), 90).convert("RGB")
    monkeypatch.setattr(direcao.imagens, "Pintor", Pintor)
    monkeypatch.setattr(direcao.imagens, "PASSOS", direcao.imagens.PASSOS)
    return feitas


def test_drafts_then_final_with_the_same_seed_and_nothing_twice(tmp_path, pintor):
    p = plano(tmp_path)
    for _ in range(2):
        assert direcao.main(["rascunhos", str(p), "--sementes", "4,5"]) == 0
        assert direcao.main(["final", str(p)]) == 0
    assert pintor == [("a boat", 4, 4), ("a boat", 5, 4), ("an empty harbor at dawn", 4, 4),
                      ("an empty harbor at dawn", 5, 4), ("an empty harbor at dawn", 5, 8)]
    assert Image.open(tmp_path / "rascunhos-cena2.jpg").size == (4 * 460, 850)
    assert {x.name for x in (tmp_path / "finais").iterdir()} == {
        "cena2-p2-s5.png", "cena2-p2-s5-zoom.jpg", "cena2-p2-s5-video.jpg"}


def test_preview_shows_what_the_text_covers_with_the_least_and_the_most_zoom(tmp_path):
    im = Image.new("RGB", (768, 1344), (90, 90, 90))
    im.paste((255, 0, 0), (0, 400, 768, 420))  # os olhos: o zoom leva a faixa para cima, na direção do título
    im.save(tmp_path / "a.png")
    par = direcao.como_no_video(tmp_path / "a.png", "")
    assert par.size == (2 * 1080, 1920)
    alturas = [min(y for y in range(400, 700) if par.getpixel((x, y))[0] > 200) for x in (100, 1180)]
    assert alturas[1] < alturas[0] - 5


def test_zoom_shows_the_whole_image_enlarged(tmp_path):
    im = Image.new("RGB", (768, 1344), (90, 90, 90))
    for x, y in ((0, 0), (764, 0), (0, 1340), (764, 1340), (380, 670)):  # cantos e centro
        im.paste((255, 0, 0), (x, y, x + 4, y + 4))
    im.save(tmp_path / "a.png")
    direcao.main(["zoom", str(tmp_path / "a.png")])
    z = Image.open(tmp_path / "a-zoom.jpg").convert("RGB")
    for x, y in ((2, 2), (2 * 660 + 2, 766), (647, 782), (2 * 660 + 647, 780 + 766)):
        r, g, _ = z.getpixel((x, y))
        assert r > 150 and g < 100, (x, y)


@pytest.mark.parametrize("ruim", [{}, {"cenas": {"1": {}}}, {"cenas": {"1": {"prompts": [" "]}}},
                                  {"cenas": {"1": {"prompts": ["a"], "escolha": [2, 1]}}}, {"cenas": {"x": {"prompts": ["a"]}}}])
def test_bad_plan_is_refused(tmp_path, capsys, ruim):
    assert direcao.main(["final", str(plano(tmp_path, ruim))]) == 2
    assert "Plano inválido" in capsys.readouterr().err


def test_final_needs_a_choice(tmp_path, capsys):
    assert direcao.main(["final", str(plano(tmp_path, {"cenas": {"1": {"prompts": ["a"]}}}))]) == 2
    assert "Falta a escolha" in capsys.readouterr().err


def test_choice_reaches_the_queue_without_touching_the_order(tmp_path):
    fila_ = tmp_path / "fila"
    nome = gravar(fila_, novo_pedido())
    pedido, p = fila_ / "pedido-1.json", plano(tmp_path / "direcao")
    antes = pedido.read_bytes()
    assert executar("rodar", fila_)[0] == 0
    primeiro = relatorio(fila_, nome)
    assert direcao.main(["aplicar", str(p), str(pedido)]) == 0
    codigo, saida = executar("rodar", fila_)
    assert codigo == 0 and "imagens: 1 a gerar, 1 reaproveitado(s)" in saida and "narração:" not in saida
    rel = relatorio(fila_, nome)
    assert rel["video"]["sha256"] != primeiro["video"]["sha256"]
    assert [a for a in rel["avisos"] if "diretor-visual" in a] == [
        "Cena 2: o diretor-visual trocou o prompt de imagem do roteiro por “an empty harbor at dawn”"]
    assert "já estava pronto" in executar("rodar", fila_)[1]
    # `refazer` dá outra imagem do mesmo prompt novo; aplicar de novo volta à escolhida.
    assert executar("refazer", pedido, "--cena", 2)[0] == 0
    refeito = relatorio(fila_, nome)
    assert refeito["cenas"][1]["versao"] == 2 and "an empty harbor" in "".join(refeito["avisos"])
    assert direcao.main(["aplicar", str(p), str(pedido)]) == 0
    assert "a gerar" not in executar("rodar", fila_)[1]
    assert relatorio(fila_, nome)["cenas"][1]["versao"] == 1
    assert pedido.read_bytes() == antes and ler_pedido(pedido)


def test_choice_for_a_scene_that_does_not_exist_changes_nothing(tmp_path, capsys):
    gravar(tmp_path / "fila", novo_pedido())
    p = plano(tmp_path / "d", {"cenas": {"9": {"prompts": ["a"], "escolha": [1, 1]}}})
    assert direcao.main(["aplicar", str(p), str(tmp_path / "fila" / "pedido-1.json")]) == 1
    assert "cenas [9]" in capsys.readouterr().err and not list((tmp_path / "fila").glob("trabalho/escolhas/direcao*"))


def test_damaged_choices_stop_that_order_with_an_explanation(tmp_path):
    fila_ = tmp_path / "fila"
    gravar(fila_, novo_pedido())
    direcao.main(["aplicar", str(plano(tmp_path / "d")), str(fila_ / "pedido-1.json")])
    (Pasta(fila_).trabalho / "escolhas" / "direcao-1.json").write_text("{}", encoding="utf-8")
    codigo, saida = executar("rodar", fila_)
    assert codigo == 1 and "diretor-visual estão danificadas" in saida
