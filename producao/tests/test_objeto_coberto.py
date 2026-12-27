"""O título ou a legenda cobriu o objeto em destaque: em 2 rodadas da mesma cena, muda a ideia, e não a semente."""
import json

import pytest

from producao import produzir
from producao.arquivos import Pasta

from .apoio import gravar, novo_pedido, videos
from .test_produzir import AGENTE, direcao, gravar_plano, ler_plano, revisar, rodar, trabalho

LUA, REFLEXO, MAR = "full moon over the sea", "moonlight on calm waves", "empty beach at low tide"


def coberto(prompt, semente=1, objeto="moon"):
    return {"rascunho": [prompt, semente], "motivo": "coberto", "objeto": objeto}


def estado(pasta, nome):
    return json.loads((pasta / "trabalho" / "producao" / f"{nome}.json").read_text(encoding="utf-8"))


def comecar(pasta, *prompts):
    """Até a primeira escolha dos rascunhos. A cena 2 fica pronta para não atrapalhar."""
    nome = gravar(pasta, novo_pedido())
    saida = rodar(pasta)[1]
    plano = {"1": {"prompts": list(prompts or (LUA, REFLEXO))}, "2": {"prompts": ["calm sea", "empty harbor"]}}
    saida = responder(pasta, nome, saida, plano)
    assert "escolher os rascunhos (cenas 1, 2)" in saida
    plano["2"]["escolha"] = [1, 1]
    return nome, plano, saida


def responder(pasta, nome, saida, plano):
    gravar_plano(pasta, nome, plano, terminei=trabalho(saida))
    codigo, saida = rodar(pasta)
    assert codigo == AGENTE, saida
    return saida


def com_a_lua_barrada(pasta):
    """Duas rodadas cobertas; na segunda, o diretor ainda insiste na Lua. A ideia 2, sem a Lua, também não agradou."""
    nome, plano, saida = comecar(pasta)
    plano["1"].update(prompts=[LUA, REFLEXO, "small moon above a lighthouse"], reprovados=[coberto(1, objeto="Full  Moon")])
    saida = responder(pasta, nome, saida, plano)
    assert "rascunhos: 1 a gerar" in saida and "SEM isso" not in saida  # uma rodada ainda não barra
    plano["1"]["prompts"].append("huge moon behind dark clouds")
    plano["1"]["reprovados"].append(coberto(3))
    return nome, plano, responder(pasta, nome, saida, plano)


def test_the_first_ideas_place_the_object_or_leave_it_out(tmp_path):
    gravar(tmp_path, novo_pedido())
    saida = rodar(tmp_path)[1]
    assert "uma ideia pede o objeto entre o título e a legenda, com a parte de cima vazia" in saida
    assert "a outra mostra o assunto sem esse objeto" in saida


def test_covered_in_two_rounds_only_ideas_without_the_object(tmp_path):
    nome, plano, saida = com_a_lua_barrada(tmp_path)
    # A ideia nova com a Lua nem é pintada; o diretor não tinha como saber, então não perde uma tentativa.
    assert "rascunhos:" not in saida and saida.count("[novo]") == 1 and "tentativa" not in saida
    assert "o texto cobriu “moon” em 2 rodadas: ideia nova, só SEM isso" in saida
    assert "a ideia 4 (“huge moon behind dark clouds”) foi recusada: tem “moon”" in saida
    assert "Cena 1: o texto já cobriu “moon” em 2 rodadas" in (direcao(tmp_path, nome) / "vetos.md").read_text(encoding="utf-8")
    assert estado(tmp_path, nome)["cenas"]["1"]["rodadas"] == 2 and estado(tmp_path, nome)["cenas"]["1"]["vetos"] == 0
    # “moonlight” não é a Lua. A ideia nova sem ela é a única pintada, e o pedido vai até o fim.
    plano["1"]["prompts"].append("moonlight over an empty beach")
    saida = responder(tmp_path, nome, saida, plano)
    assert "rascunhos: 1 a gerar" in saida and "escolher os rascunhos (cenas 1)" in saida
    plano["1"]["escolha"] = [5, 1]
    saida = responder(tmp_path, nome, saida, plano)
    assert "conferir as imagens finais" in saida
    for c in plano.values():
        c["final_conferido"] = c["escolha"]
    gravar_plano(tmp_path, nome, plano, terminei=trabalho(saida))
    assert "julgar as imagens (cenas 1, 2)" in rodar(tmp_path)[1]
    revisar(tmp_path, nome)
    assert "julgar o vídeo" in rodar(tmp_path)[1]
    revisar(tmp_path, nome)
    assert "entregar ao usuário" in rodar(tmp_path)[1] and f"{nome}.mp4" in videos(tmp_path)


def test_insisting_on_the_object_stops_at_the_usual_limit(tmp_path):
    nome, plano, saida = com_a_lua_barrada(tmp_path)
    for vez in (1, 2, 3):
        saida = responder(tmp_path, nome, saida, plano)
        assert "rascunhos:" not in saida and "imagens:" not in saida
        assert ("este pedido parou" if vez == 3 else f"tentativa {vez} de 3") in saida
    assert "recusada: tem “moon”" in saida


def test_new_seed_of_a_covered_idea_has_its_own_reason(tmp_path):
    nome, plano, saida = comecar(tmp_path, LUA, "low moon near the horizon")
    plano["1"].update(prompts=[*plano["1"]["prompts"], "moon and a boat"], reprovados=[coberto(1)])
    saida = responder(tmp_path, nome, saida, plano)
    plano["1"].update(sementes=[1, 2], escolha=[3, 2], reprovados=[coberto(3)])
    saida = responder(tmp_path, nome, saida, plano)
    assert "tentativa" not in saida and "SEM isso" in saida and "rascunhos:" not in saida
    saida = responder(tmp_path, nome, saida, plano)
    assert "tentativa 1 de 3" in saida and "a escolha [3, 2] é uma semente nova de uma ideia com o objeto" in saida


def test_two_drafts_of_one_round_count_once_and_a_record_is_not_lost(tmp_path):
    nome, plano, saida = comecar(tmp_path, LUA, "moon behind clouds")
    plano["1"].update(prompts=[LUA, "moon behind clouds", "moon and a boat"], reprovados=[coberto(1), coberto(2), coberto(1)])
    saida = responder(tmp_path, nome, saida, plano)
    assert "rascunhos: 1 a gerar" in saida and "SEM isso" not in saida
    assert len(estado(tmp_path, nome)["cenas"]["1"]["cobertos"]) == 2
    # Ele reescreve o plano e apaga o registro antigo: a primeira rodada continua contando.
    plano["1"].update(prompts=[*plano["1"]["prompts"], MAR], reprovados=[coberto(3)])
    saida = responder(tmp_path, nome, saida, plano)
    assert "rascunhos: 1 a gerar" in saida and "SEM isso" in saida


def test_a_draft_already_seen_and_not_covered_can_still_be_chosen(tmp_path):
    nome, plano, saida = comecar(tmp_path, LUA, "low moon near the horizon")
    plano["1"].update(prompts=[*plano["1"]["prompts"], "moon and a boat"], reprovados=[coberto(1)])
    saida = responder(tmp_path, nome, saida, plano)
    plano["1"].update(reprovados=[coberto(1), coberto(3)], escolha=[2, 1])
    saida = responder(tmp_path, nome, saida, plano)
    assert "conferir as imagens finais (cenas 1, 2)" in saida


def test_a_covered_draft_cannot_be_chosen(tmp_path):
    nome, plano, saida = comecar(tmp_path)
    plano["1"].update(reprovados=[coberto(1)], escolha=[1, 1])
    saida = responder(tmp_path, nome, saida, plano)
    assert "imagens:" not in saida and "a escolha [1, 1] é um rascunho que você reprovou porque o texto cobre o objeto" in saida


def test_covered_only_in_the_final_image_counts_too(tmp_path):
    nome, plano, saida = comecar(tmp_path)
    plano["1"].update(prompts=[LUA, REFLEXO, "moon and a boat"], escolha=[3, 1])  # escolheu sem passar pela folha
    saida = responder(tmp_path, nome, saida, plano)
    assert "conferir as imagens finais" in saida
    plano["1"].update(prompts=[*plano["1"]["prompts"], MAR], escolha=None, reprovados=[coberto(1), coberto(3)])
    plano["2"]["final_conferido"] = [1, 1]
    saida = responder(tmp_path, nome, saida, plano)
    assert "o texto cobriu “moon” em 2 rodadas" in saida and "rascunhos: 1 a gerar" in saida


@pytest.mark.parametrize("reprovados, motivo", [
    (None, ""), ([], ""), ([{"rascunho": [1, 1], "motivo": "mão deformada"}], ""),
    ("a Lua", "não está no formato"), ([7, None], "não está no formato"),
    ([coberto(9)], "você ainda não viu esse rascunho"), ([coberto(1, 5)], "você ainda não viu esse rascunho"),
    ([{"motivo": "coberto"}], "você ainda não viu esse rascunho"), ([coberto(True)], "você ainda não viu esse rascunho"),
    ([coberto(1, objeto="Lua")], "deve ser uma palavra do prompt"), ([coberto(1, objeto=["moon"])], "deve ser uma palavra do prompt"),
    ([coberto(1, objeto="")], "deve ser uma palavra do prompt"), ([coberto(1, objeto="over the")], "não é o nome de um objeto"),
])
def test_a_missing_or_wrong_record_never_holds_the_order(tmp_path, reprovados, motivo):
    nome, plano, saida = comecar(tmp_path)
    plano["1"].update(prompts=[LUA, REFLEXO, MAR], reprovados=reprovados)
    saida = responder(tmp_path, nome, saida, plano)
    assert "rascunhos: 1 a gerar" in saida and "tentativa" not in saida and "recusad" not in saida
    assert not estado(tmp_path, nome)["cenas"]["1"]["cobertos"]
    assert motivo in saida if motivo else "não conta" not in saida
    plano["1"]["prompts"].append("grey dunes")
    assert "não conta" not in responder(tmp_path, nome, saida, plano)  # é dito uma vez só


def test_block_lost_between_the_sheet_and_the_state(tmp_path):
    """A máquina cai antes de gravar o estado: a rodada não se perde nem conta em dobro."""
    nome, plano, saida = comecar(tmp_path)
    arquivo = tmp_path / "trabalho" / "producao" / f"{nome}.json"
    plano["1"].update(prompts=[LUA, REFLEXO, "moon and a boat"], reprovados=[coberto(1)])
    for _ in range(2):  # o mesmo bloco, repetido a partir do estado antigo; a folha da primeira vez já está na pasta
        antes = arquivo.read_bytes()
        repetida = responder(tmp_path, nome, saida, plano)
        assert "escolher os rascunhos (cenas 1)" in repetida
        depois = estado(tmp_path, nome)["cenas"]["1"]
        assert [r for *_, r in depois["mostrados"]] == [1, 1, 2] and len(depois["cobertos"]) == 1
        arquivo.write_bytes(antes)
    saida = responder(tmp_path, nome, saida, plano)
    plano["1"].update(prompts=[*plano["1"]["prompts"], MAR], reprovados=[coberto(1), coberto(3)])
    assert "o texto cobriu “moon” em 2 rodadas" in responder(tmp_path, nome, saida, plano)


def test_an_order_from_the_previous_version_continues(tmp_path):
    """Estado e plano sem os campos novos, no meio dos rascunhos."""
    nome, plano, saida = comecar(tmp_path)
    arquivo = tmp_path / "trabalho" / "producao" / f"{nome}.json"
    velho = estado(tmp_path, nome)
    del velho["selo"]
    for c in velho["cenas"].values():
        for campo in ("mostrados", "cobertos", "conta_desde"):
            del c[campo]
    velho["diretor"].pop("ignorados", None)
    velho["diretor"].pop("dizer", None)
    Pasta(tmp_path).gravar_registro(arquivo, velho)
    plano["1"]["prompts"].append("moon and a boat")
    saida = responder(tmp_path, nome, saida, plano)
    assert "rascunhos: 1 a gerar" in saida and "SEM isso" not in saida
    plano["1"]["escolha"] = [1, 1]
    assert "conferir as imagens finais (cenas 1, 2)" in responder(tmp_path, nome, saida, plano)


def test_refused_by_the_user_starts_the_count_again(tmp_path):
    nome, plano, saida = com_a_lua_barrada(tmp_path)
    codigo, saida = rodar(tmp_path, "--pedido", "pedido-1.json", "--recusar", "1", "--motivo", "quero a Lua")
    assert codigo == AGENTE
    plano = ler_plano(tmp_path, nome)
    saida = responder(tmp_path, nome, saida, plano)
    assert "rascunhos: 1 a gerar" in saida and "SEM isso" not in saida  # a ideia 4, com a Lua, voltou a valer


@pytest.mark.parametrize("objeto, texto, tem", [
    ("moon", "Full Moon at night", True), ("moon", "two moons", True), ("moon", "moonlight on water", False),
    ("sun", "sunset sky", False), ("full moon", "full moon", True), ("full moon", "a moon", False), ("c++", "c++ book", False),
])
def test_whole_words(objeto, texto, tem):
    assert produzir._tem(objeto, texto) is tem


def test_a_scene_without_the_object_is_not_asked_for_it_again(tmp_path):
    """Todas as ideias da cena 1 ficaram cobertas: o pedido de ideias novas não pode mandar pôr o objeto de volta."""
    nome, plano, saida = comecar(tmp_path, LUA, "low moon near the horizon")
    plano["1"].update(prompts=[*plano["1"]["prompts"], "moon and a boat"], reprovados=[coberto(1), coberto(2)])
    saida = responder(tmp_path, nome, saida, plano)
    plano["1"]["reprovados"] = [coberto(3)]
    saida = responder(tmp_path, nome, saida, plano)
    assert "[novo] diretor-visual: escrever as ideias (cenas 1)" in saida and "SEM isso" in saida
    assert "uma ideia pede o objeto" not in saida and "tentativa" not in saida
