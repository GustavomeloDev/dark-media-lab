"""As regras da conferência, com o que os ouvintes disseram anotado à mão (sem modelos)."""
import pytest

from producao.comparar import decidir, ouvir_sozinha, palavras, trocas

FRASE = "e o sal segue viagem"


def ouvido(texto=FRASE, duvidas=(), sobra_s=0.0, volume_final=0.0):
    return {"ouvido": texto, "sobra_s": sobra_s, "volume_final": volume_final, "duvidas": [
        {"tipo": t, "posicao": i, "palavra": p, "troca": x, "margem": m, **({"recortes": r} if r else {})}
        for t, i, p, x, m, r in duvidas]}


@pytest.mark.parametrize("a, b", [
    ("Têm 21 pessoas pra ver.", "tem vinte e uma pessoas para ver"), ("45 a 60% deles", "45% a 60% deles"),
    ("O rio secou", "O riu secou"), ("Às 14h30", "às 14h30"), ("O DNA, enfim", "o DNA enfim"), ("catorze", "14"),
])
def test_same_speech_written_differently_is_equal(a, b):
    assert palavras(a) == palavras(b)


@pytest.mark.parametrize("a, b", [
    ("sal", "sol"), ("45 a 60%", "45 a 70%"), ("21 pessoas", "vinte e um pessoas"), ("a avó", "a avô"),
    ("não prova", "prova"), ("os cães", "o cães"), ("rio também", "pio também"),
])
def test_different_speech_is_different(a, b):
    assert palavras(a) != palavras(b)


def test_every_kind_of_small_swap_is_asked():
    frases = {(t, x): " ".join(f) for t, _, x, f in trocas("vinte e uma facas de sal".split())}
    assert frases["letra", "sol"] == "vinte e uma facas de sol"
    assert frases["letra", "vacas"] == "vinte e uma vacas de sal"
    assert frases["numero", "trinta"] == "trinta e uma facas de sal"
    assert frases["numero", "um"] == "vinte e um facas de sal"
    assert frases["repetida", "facas facas"] == "vinte e uma facas facas de sal"
    assert "vinte e uma de sal" in [" ".join(f) for t, _, _, f in trocas("vinte e uma facas de sal".split()) if t == "falta"]
    assert ("cortada", "sa") in frases
    assert ("letra", "avô") in {(t, x) for t, _, x, _ in trocas(["avó"])}
    assert ("letra", "riu") not in {(t, x) for t, _, x, _ in trocas(["rio"])}  # soa igual


def letras(p):
    return {x for t, _, x, _ in trocas([p]) if t == "letra"}


@pytest.mark.parametrize("palavra, iguais", [
    ("vírgula", {"vírgola"}), ("século", {"sécolo"}), ("número", {"númeru", "númiro"}), ("época", {"épuca"}),
    ("difícil", {"difícel"}), ("homem", {"homim"}), ("história", {"histórea"}), ("vírgulas", {"vírgolas"}),
])
def test_weak_vowels_after_the_stressed_one_sound_the_same(palavra, iguais):
    assert not iguais & letras(palavra)


@pytest.mark.parametrize("palavra, trocas_ouvidas", [
    ("sal", {"sol", "sul", "sel"}), ("sol", {"sal", "sul"}), ("avó", {"avô", "avu"}), ("avô", {"avó"}),
    ("vírgula", {"vurgula", "vérgula", "vírgala", "vírgela", "vírguli", "vírgóla"}),  # tônica, e fraca com outro som
    ("muito", {"mueto"}), ("herói", {"heróe"}), ("evapora", {"evapura"}), ("boceje", {"boceja", "bocije"}), ("medo", {"mido"}), ("pelo", {"pilo"}),  # tônica sem acento
    ("energia", {"energea"}), ("segue", {"sigue"}), ("aqui", {"aque"}), ("tatu", {"tato"}),  # tônica no fim
    ("comeu", {"comiu"}), ("céu", {"céo"}), ("mãe", {"mãi"}), ("sem", {"sim"}), ("assim", {"assem"}),
    ("coração", {"curação", "caração"}), ("bonito", {"bunito", "boneto"}),  # antes dela, nada muda
])
def test_stressed_and_earlier_vowels_are_still_asked(palavra, trocas_ouvidas):
    if palavra in ("herói", "aqui", "tatu", "comeu", "céu", "mãe"):  # algumas já eram a mesma fala na versão 1
        trocas_ouvidas = {t for t in trocas_ouvidas if palavras(t) != palavras(palavra)}
    assert trocas_ouvidas <= letras(palavra)


def test_weak_vowel_false_alarm_passes_and_the_word_is_still_checked():
    """“São 34,4 gramas por litro.” foi reprovada quatro vezes por “vírgola”."""
    frase = "são trinta e quatro vírgula quatro gramas por litro"
    assert "vírgola" not in {x for _, _, x, _ in trocas(frase.split())}
    r = decidir(frase, ouvido(frase, [("letra", 4, "vírgula", "vírgala", -8, [-9, -9])]))
    assert not r["aprovada"]


def test_right_speech_passes():
    r = decidir(FRASE, ouvido(duvidas=[("letra", 2, "sal", "sol", 9.1, None)]))
    assert r == {"aprovada": True, "nota": 9.1, "motivo": ""}


def test_false_alarm_is_settled_by_the_word_alone():
    duvida = ("letra", 2, "sal", "sol", -5.85, [11.95, 13.13])
    assert decidir(FRASE, ouvido(duvidas=[duvida]))["aprovada"]
    for recortes in (None, [11.95, 4.0], [-6.6, -10.5]):  # sem prova forte nas duas medidas, reprova
        r = decidir(FRASE, ouvido(duvidas=[(*duvida[:5], recortes)]))
        assert not r["aprovada"] and "“sol” no lugar de “sal”" in r["motivo"]


def test_swap_heard_only_in_the_word_alone_rejects():
    """O Whisper escreve a palavra que faz sentido e o som da frase fica em dúvida: decide a palavra sozinha."""
    def quase(margem, recortes, palavra="sal", troca="sol"):
        return decidir(FRASE, ouvido(duvidas=[("letra", 2, palavra, troca, margem, recortes)]))["aprovada"]
    assert not quase(1.03, [-12.5, -9.9]) and not quase(9.1, [-9.2, -8.8])
    assert quase(1.03, [-12.5, -4.9]) and quase(1.03, [3.3, 2.5]) and quase(1.03, None) and quase(10.0, [-12.0, -12.0])
    assert quase(5.0, [-8.4, -12.0], "sem", "sim")  # em português, “sem” soa quase “sim”
    assert not decidir(FRASE, ouvido(duvidas=[("letra", 1, "sem", "sim", -3.0, [-8.4, -12.0])]))["aprovada"]
    r = decidir(FRASE, ouvido(duvidas=[("letra", 2, "sal", "sol", 9.1, [-9.2, -8.8])]))
    assert r["nota"] < 5 and "“sol” no lugar de “sal”" in r["motivo"]


def test_real_swap_is_never_open_to_the_tie_break():
    r = decidir(FRASE, ouvido("e o sol segue viagem", [("letra", 2, "sal", "sol", -3.0, [15.0, 15.0])]))
    assert not r["aprovada"] and "Whisper ouviu" in r["motivo"]  # o Whisper discorda: o recorte não salva
    certeza = ("letra", 2, "sal", "sol", -16.1, [15.0, 15.0])
    assert not decidir(FRASE, ouvido(duvidas=[certeza]))["aprovada"]
    assert not ouvir_sozinha(ouvido(duvidas=[certeza])["duvidas"][0])
    assert not ouvir_sozinha({"tipo": "falta", "margem": -3.0})


@pytest.mark.parametrize("duvida, trecho", [
    (("falta", 2, "sal", "", -20, None), "faltar “sal”"), (("repetida", 2, "sal", "sal sal", -9, None), "repetido “sal”"),
    (("cortada", 4, "viagem", "via", -20, None), "cortada"), (("numero", 1, "sessenta", "setenta", -20, None), "“setenta”"),
])
def test_other_errors_heard_only_by_the_sound_reject(duvida, trecho):
    r = decidir(FRASE, ouvido(duvidas=[duvida]))
    assert not r["aprovada"] and trecho in r["motivo"]


def test_small_word_swallowed_by_its_neighbour_is_normal_speech():
    def falta(texto, i, palavra, margem):
        return decidir(texto, ouvido(texto, [("falta", i, palavra, "", margem, None)]))["aprovada"]
    assert falta("a chuva renova a água", 3, "a", -5.8) and falta("vinte e um cães", 1, "e", -5.5)
    assert not falta("ele entende o que você diz", 2, "o", -9.4) and not falta("a chuva renova a água", 3, "a", -30)


def test_extra_sound_after_the_last_word_rejects():
    assert decidir(FRASE, ouvido(sobra_s=0.1))["aprovada"]
    assert "depois da última palavra" in decidir(FRASE, ouvido(sobra_s=1.3))["motivo"]


def test_audio_that_stops_while_the_voice_is_loud_rejects():
    assert decidir(FRASE, ouvido(volume_final=0.04))["aprovada"]
    assert "final cortado" in decidir(FRASE, ouvido(volume_final=0.13))["motivo"]


def test_best_take_is_the_one_with_least_doubt():
    limpa = decidir(FRASE, ouvido(duvidas=[("letra", 2, "sal", "sol", 12, None)]))
    desempatada = decidir(FRASE, ouvido(duvidas=[("letra", 2, "sal", "sol", -4, [12, 13])]))
    trocada = decidir(FRASE, ouvido("e o sol segue viagem", [("letra", 2, "sal", "sol", -4, None)]))
    assert limpa["nota"] > desempatada["nota"] > trocada["nota"]
