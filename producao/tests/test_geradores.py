"""Gerador escolhido por etapa, vozes em paralelo e o que o relatório guarda de cada frase."""
import os

import pytest

from producao import geradores
from producao.arquivos import Itens, Pasta
from producao.fila import Escolha, Producao, repartir
from producao.geradores import real
from producao.pedido import ler_pedido

from .apoio import executar, gravar, novo_pedido, relatorio, videos

FALA_REAL = {"narracao": "real", "conferencia": "real", "imagem": "falso", "montagem": "falso"}


def test_generator_is_chosen_step_by_step():
    assert set(geradores.escolher("real").values()) == {"real"}
    assert geradores.escolher("conferencia=real,narracao=real") == FALA_REAL
    assert set(geradores.escolher("falso").values()) == {"falso"}
    for texto in ("falso", "real", "narracao=real", "imagem=real,montagem=real"):
        assert geradores.descrever(geradores.escolher(texto)) == texto
    for ruim in ("", "outro", "voz=real", "narracao=outro", "narracao", "imagem=", "real,falso"):
        with pytest.raises(ValueError):
            geradores.escolher(ruim)


def test_unavailable_generator_is_a_usage_error(tmp_path):
    gravar(tmp_path, novo_pedido())
    codigo, saida = executar("rodar", tmp_path, "--gerador", "imagem=outro")
    assert codigo == 2 and "gerador inválido" in saida


def test_real_voice_without_models_explains_and_produces_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("DML_MODELOS", str(tmp_path / "nenhum"))
    gravar(tmp_path / "fila", novo_pedido())
    codigo, saida = executar("rodar", tmp_path / "fila", "--gerador", "real")
    assert codigo == 1 and "Traceback" not in saida, saida
    assert "requisitos-real.txt" in saida or "baixar-modelos" in saida
    assert not (tmp_path / "nenhum").exists() and not (tmp_path / "fila" / "saida").exists()


def test_report_says_what_is_still_fake_and_refazer_keeps_the_generator(tmp_path):
    gravar(tmp_path, novo_pedido())
    caminho = tmp_path / "pedido-1.json"
    pasta = Pasta(tmp_path)
    p = Producao(pasta, -1, ler_pedido(caminho), caminho, None, "real")
    assert p.rel["avisos"] == [] and p.rel["gerador"] == "real" and p.comando.endswith("pedido-1.json --gerador real")
    p = Producao(pasta, -1, ler_pedido(caminho), caminho, None, "narracao=real,conferencia=real")
    [aviso] = p.rel["avisos"]
    assert "imagens" in aviso and "montagem" in aviso and "voz" not in aviso and "conferência" not in aviso
    p = Producao(pasta, -1, ler_pedido(caminho), caminho, None, "narracao=real")
    assert "conferência" in p.rel["avisos"][0] and p.comando.endswith("--gerador narracao=real")
    assert not Producao(pasta, -1, ler_pedido(caminho), caminho, None, "falso").comando.endswith("falso")


def test_changing_one_steps_generator_keeps_the_others_work(tmp_path):
    gravar(tmp_path, novo_pedido())
    caminho = tmp_path / "pedido-1.json"

    def chaves(gerador):
        p = Producao(Pasta(tmp_path), -1, ler_pedido(caminho), caminho, None, gerador)
        return {e: p._chave(e, x=1) for e in geradores.ETAPAS}
    falso, real_ = chaves("falso"), chaves("narracao=real,conferencia=real")
    assert {e for e in falso if falso[e] != real_[e]} == {"narracao", "conferencia"}


def test_work_is_split_evenly_and_in_order():
    itens = [{"texto": "x" * n} for n in (50, 10, 40, 20, 30)]
    partes = repartir(itens, 2)
    assert sorted(len(i["texto"]) for p in partes for i in p) == [10, 20, 30, 40, 50]
    assert [sum(len(i["texto"]) for i in p) for p in partes] in ([80, 70], [70, 80], [90, 60], [60, 90])
    assert all(p == [i for i in itens if i in p] for p in partes)
    assert repartir(itens[:1], 2) == [itens[:1]] and repartir(itens, 1) == [itens]


def test_two_voices_at_once_and_one_dying(tmp_path):
    nome = gravar(tmp_path, novo_pedido(cenas=(("Casa azul. Casa bege. Casa rosa. Casa roxa.", "", "a calm sea"),)))
    falso = {"processos": {"narracao": 2},
             "falhas": [{"etapa": "narracao", "contem": "bege", "acao": "morrer", "uma_vez": str(tmp_path / "marca")}]}
    codigo, saida = executar("rodar", tmp_path, falso=falso)
    assert codigo == 0 and videos(tmp_path) == [f"{nome}.mp4"], saida
    voz = relatorio(tmp_path, nome)["etapas"][0]
    assert voz["novos"] == 4 and voz["processos"] == 3  # duas juntas; depois uma só, para as duas que faltaram
    assert len(voz["falhas"]) == 1 and "memória" in voz["falhas"][0]


def test_new_reading_of_a_number_narrates_again(tmp_path, monkeypatch):
    gravar(tmp_path, novo_pedido())
    caminho = tmp_path / "pedido-1.json"
    p = Producao(Pasta(tmp_path), -1, ler_pedido(caminho), caminho, None, "falso")
    frase = Escolha("Eram 21.", 0, "", 1)
    antes = p._tomada(frase, 1)
    monkeypatch.setattr("producao.fila.falado", lambda t: "Eram vinte e uma.")
    depois = p._tomada(frase, 1)
    assert antes["texto"] == "Eram vinte e um." and depois["chave"] != antes["chave"]


def test_numbers_are_spoken_but_reported_as_written(tmp_path):
    cenas = (("Eram 21 pessoas. A NOAA mediu 45 a 60%.", "Título\nDetalhe", "a calm sea"),)
    nome = gravar(tmp_path, novo_pedido(cenas=cenas))
    assert "“NOAA”: sigla que não conheço" in executar("validar", tmp_path)[1]
    codigo, saida = executar("rodar", tmp_path, falso={"reprovar": ["vinte e uma pessoas"]})
    assert codigo == 3, saida  # a voz e a conferência receberam o número por extenso
    rel = relatorio(tmp_path, nome)
    assert [f["texto"] for f in rel["frases"]] == ["Eram 21 pessoas.", "A NOAA mediu 45 a 60%."]
    assert any(a.startswith("Frase 2: “NOAA”") for a in rel["avisos"])
    texto = (tmp_path / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8")
    assert "Eram 21 pessoas." in texto and "vinte" not in texto


def test_report_keeps_every_try_and_the_time_of_every_word(tmp_path):
    cenas = (("Eram 21 pessoas. Outra frase.", "Título\nDetalhe", "a calm sea"),)
    nome = gravar(tmp_path, novo_pedido(cenas=cenas))
    executar("rodar", tmp_path, falso={"reprovar": ["pessoas"]})
    a, b = relatorio(tmp_path, nome)["frases"]
    assert [t["tentativa"] for t in a["tomadas"]] == [1, 2, 3, 4] and not any(t["aprovada"] for t in a["tomadas"])
    assert a["tentativa_usada"] == max(a["tomadas"], key=lambda t: t["nota"])["tentativa"] and len(b["tomadas"]) == 1
    assert [p[0] for p in a["palavras"]] == ["Eram", "21", "pessoas."]
    for f in (a, b):
        tempos = [t for p in f["palavras"] for t in p[1:]]
        assert tempos == sorted(tempos) and f["inicio_s"] <= tempos[0] and tempos[-1] <= f["fim_s"] + 0.02
    inicio, fim = a["palavras"][1][1:]
    assert fim - inicio == pytest.approx(3 / 5 * (a["fim_s"] - a["inicio_s"]), abs=0.03)  # “vinte e uma”: 3 de 5 palavras
    texto = (tmp_path / "saida" / f"{nome}-relatorio.txt").read_text(encoding="utf-8")
    assert texto.count("reprovada: reprovação simulada") == 4 and texto.count("(usada)") == 1


def test_real_voice_uses_two_processes_only_if_they_fit(monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    for gb, n in ((15, 2), (9, 1), (3, 1)):
        monkeypatch.setattr(real, "_memoria_livre", lambda gb=gb: gb * 2**30)
        assert real.processos("narracao") == real.processos("conferencia") == n


def test_reference_voice_is_the_documented_one(monkeypatch, tmp_path):
    from producao.arquivos import ErroProducao, sha256_arquivo
    assert sha256_arquivo(real.VOZ) == real.VOZ_SHA256
    leia = (real.VOZ.parent / "LEIA.md").read_text(encoding="utf-8")
    assert real.VOZ_SHA256 in leia and "CC0" in leia
    monkeypatch.setattr(real.modelos, "verificar", lambda: None)
    real.verificar(["narracao"])
    monkeypatch.setattr(real, "VOZ", tmp_path / "outra.wav")
    with pytest.raises(ErroProducao, match="voz de referência"):
        real.verificar(["narracao"])
