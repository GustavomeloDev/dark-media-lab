import pytest

from producao.leitura import falado, ler, tempos_do_original


def dito(texto):
    return falado(texto), len(ler(texto)[1])


@pytest.mark.parametrize("texto, esperado", [
    ("De 45 a 60% dos adultos.", "De quarenta e cinco a sessenta por cento dos adultos."),
    ("Num estudo com 109 adultos, sim.", "Num estudo com cento e nove adultos, sim."),
    ("Num teste, 21 cães pegaram.", "Num teste, vinte e um cães pegaram."),
    ("A nota foi 2,5.", "A nota foi dois vírgula cinco."),
    ("São 3.000 pessoas.", "São três mil pessoas."),
    ("Foi em 2017.", "Foi em dois mil e dezessete."),
    ("2017", "dois mil e dezessete"), ("3.000", "três mil"), ("2,5", "dois vírgula cinco"),
    ("Leia Jonas 1:17.", "Leia Jonas um, dezessete."),
    ("Acordou às 1:17.", "Acordou às uma e dezessete."), ("às 14:00", "às quatorze horas"),
    ("Eram 21 pessoas.", "Eram vinte e uma pessoas."), ("Durou 2 horas.", "Durou duas horas."),
])
def test_numbers_asked_for_are_read_without_doubt(texto, esperado):
    assert dito(texto) == (esperado, 0)


@pytest.mark.parametrize("texto, esperado", [
    ("Foi “aprox.” isso, etc.!", "Foi “aproximadamente” isso, etcétera!"),
    ("1 pessoa e 1 cão", "uma pessoa e um cão"), ("2 vezes", "duas vezes"), ("2 dias", "dois dias"),
    ("200 mil pessoas", "duzentas mil pessoas"), ("2 milhões de pessoas", "dois milhões de pessoas"),
    ("1.000.000 pessoas", "um milhão de pessoas"), ("21 grandes regiões", "vinte e uma grandes regiões"),
    ("21 a 32 semanas", "vinte e uma a trinta e duas semanas"), ("2 das 10 pessoas", "duas das dez pessoas"),
    ("1 em cada 3 pessoas", "uma em cada três pessoas"), ("21% das pessoas", "vinte e um por cento das pessoas"),
    ("22 cientistas", "vinte e dois cientistas"), ("2 problemas", "dois problemas"), ("2 mãos", "duas mãos"),
    ("As 2 dormiram", "As duas dormiram"), ("2,5 horas", "duas vírgula cinco horas"),
    ("2 de março", "dois de março"), ("em 2002 pessoas viram", "em dois mil e dois pessoas viram"),
])
def test_gender_follows_what_is_counted(texto, esperado):
    assert dito(texto) == (esperado, 0)


@pytest.mark.parametrize("n, esperado", [
    (0, "zero"), (16, "dezesseis"), (20, "vinte"), (100, "cem"), (101, "cento e um"), (999, "novecentos e noventa e nove"),
    (1000, "mil"), (1100, "mil e cem"), (1234, "mil duzentos e trinta e quatro"), (2005, "dois mil e cinco"),
    (1_500_000, "um milhão e quinhentos mil"), (2_000_000_000, "dois bilhões"),
    (1_001_001, "um milhão mil e um"),
])
def test_cardinals(n, esperado):
    from producao.leitura import cardinal
    assert cardinal(n) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("45-60%", "quarenta e cinco a sessenta por cento"), ("0,05 mm", "zero vírgula zero cinco milímetros"),
    ("R$ 2,5 milhões", "dois vírgula cinco milhões de reais"), ("R$ 1,50", "um real e cinquenta centavos"),
    ("37 °C", "trinta e sete graus Celsius"), ("10km/h", "dez quilômetros por hora"),
    ("14h30", "quatorze horas e trinta minutos"), ("1º lugar", "primeiro lugar"), ("a 2ª vez", "a segunda vez"),
    ("século XIX", "século dezenove"), ("1/3 deles", "um terço deles"), ("Dr. Silva", "doutor Silva"),
    ("O DNA e a NASA", "O dê êne á e a nasa"), ("CO2", "cê ó dois"), ("vitamina B12", "vitamina bê doze"),
    ("~118 casos", "cerca de cento e dezoito casos"), ("isso NÃO é", "isso NÃO é"), ("— Sim, disse.", "— Sim, disse."),
    ("“Foram 3”, disse", "“Foram três”, disse"), ("1 de janeiro", "primeiro de janeiro"),
])
def test_known_symbols_and_acronyms(texto, esperado):
    assert dito(texto) == (esperado, 0)


@pytest.mark.parametrize("texto, trecho", [
    ("A NOAA mediu.", "NOAA"), ("Deu 1:17 no fim.", "1:17"), ("Eram 21.", "21."), ("21 xpto", "21"), ("2.5 metros", "2.5"),
    ("a/b", "a/b"), ("isso → aquilo", "→"), ("5/7 deles", "5/7"), ("agente 007", "007"), ("3,000 pessoas", "3,000"),
    ("118 mg/L", "mg/L"), ("Pedro II", "II"), ("veja @perfil", "@perfil"), ("9" * 20 + " anos", "9" * 20),
    ("Diga x=2", "x=2"), ("bom 👍", "👍"), ("60-45 anos", "60-45"),
])
def test_what_it_cannot_read_becomes_a_warning(texto, trecho):
    _, avisos = ler(texto)
    assert len(avisos) == 1 and avisos[0].startswith(f"“{trecho}”")


def test_original_text_is_kept_piece_by_piece():
    texto = "Em 2017,  45 a 60% → R$ 2,5 milhões (a NOAA disse)."
    assert " ".join(t.original for t in ler(texto)[0]) == " ".join(texto.split())


def test_word_times_return_to_the_original_words():
    texto = "Só 21 cães → 45 a 60%."
    n = len("só vinte e um cães quarenta e cinco a sessenta por cento".split())
    tempos = tempos_do_original(texto, [[i, i + 1] for i in range(n)])
    assert tempos == [["Só", 0, 1], ["21", 1, 4], ["cães →", 4, 5], ["45", 5, 8], ["a", 8, 9], ["60%.", 9, 12]]
    assert tempos_do_original("→ sim", [[0, 1]]) == [["→ sim", 0, 1]]
    with pytest.raises(ValueError):
        tempos_do_original(texto, [[0, 1]] * (n + 1))
