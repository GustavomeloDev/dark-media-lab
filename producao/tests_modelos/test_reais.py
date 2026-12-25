"""Voz, conferência e imagem de verdade. Fora da suíte automática: precisa das bibliotecas e dos modelos, e leva de 5 a 10
minutos, conforme o processador.

    .venv-producao/bin/python -m pip install pytest
    .venv-producao/bin/python -m pytest producao/tests_modelos -s"""
import io
import socket

import pytest

from producao import modelos
from producao.arquivos import ErroProducao
from producao.geradores import real
from producao.leitura import falado

try:
    modelos.verificar()
except ErroProducao as e:
    pytest.skip(str(e), allow_module_level=True)

CERTAS = ["E o sal segue viagem.", "Num estudo com 109 adultos, 45 a 60% bocejaram."]
TROCAS = [("E o sal segue viagem.", "E o sol segue viagem."), ("O estudo ouviu 109 adultos.", "O estudo ouviu 119 adultos.")]


@pytest.fixture(scope="module")
def ouvidas(tmp_path_factory):
    """[(roteiro, dito, resultado, áudio)], tudo sem internet."""
    def proibido(*_a, **_k):
        raise AssertionError("tentou usar a internet")
    com_rede, socket.socket.connect = socket.socket.connect, proibido
    try:
        pasta, falas = tmp_path_factory.mktemp("voz"), []
        real.preparar("narracao")
        for i, (roteiro, dito) in enumerate([(t, t) for t in CERTAS for _ in range(2)] + TROCAS):
            audio = pasta / f"{i}.wav"
            audio.write_bytes(real.narrar(falado(dito), 9000 + i))
            falas.append((roteiro, dito, audio))
        real.preparar("conferencia")
        return [(r, d, real.conferir(a, falado(r)), a) for r, d, a in falas]
    finally:
        socket.socket.connect = com_rede


def test_right_sentences_pass_in_at_least_one_of_two_tries(ouvidas):
    for texto in CERTAS:
        feitas = [r for roteiro, dito, r, _ in ouvidas if roteiro == dito == texto]
        assert any(r["aprovada"] for r in feitas), [r["motivo"] for r in feitas]


def test_swapped_words_are_rejected(ouvidas):
    trocadas = [(dito, r) for roteiro, dito, r, _ in ouvidas if roteiro != dito]
    assert len(trocadas) == 2 and not [d for d, r in trocadas if r["aprovada"]]


def test_word_times_cover_the_speech(ouvidas):
    for roteiro, _, r, audio in ouvidas:
        import soundfile
        tempos = [t for palavra in r["palavras"] for t in palavra]
        assert len(r["palavras"]) == len(falado(roteiro).split())
        assert tempos == sorted(tempos) and tempos[-1] <= soundfile.info(audio).duration


def test_audio_keeps_the_watermark(ouvidas):
    import librosa
    import perth
    for *_, audio in ouvidas:
        onda, hz = librosa.load(io.BytesIO(audio.read_bytes()), sr=None)
        assert perth.PerthImplicitWatermarker().get_watermark(onda, sample_rate=hz) == 1.0


def test_image_is_vertical_repeatable_and_reads_a_long_prompt_whole(monkeypatch):
    def proibido(*_a, **_k):
        raise AssertionError("tentou usar a internet")
    monkeypatch.setattr(socket.socket, "connect", proibido)
    from PIL import Image
    real._modelo = None  # voz e imagem nunca ficam juntas na memória
    real.preparar("imagem")
    comprido = ("realistic photograph of an old wooden pier on a calm lake at dawn, soft mist over the water, " * 5
                + "a bright red rowing boat in the foreground")
    assert real.avisos_da_imagem("a calm sea") == [] and "2 partes" in real.avisos_da_imagem(comprido)[0]
    dados = real.imaginar(comprido, 7)
    imagem = Image.open(io.BytesIO(dados))
    assert imagem.size == (768, 1344) and imagem.mode == "RGB" and not real.imagens.lisa(imagem)
    assert real.imaginar(comprido, 7) == dados
