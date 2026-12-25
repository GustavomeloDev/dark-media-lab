"""Como a voz lê números, símbolos e siglas. Só o texto falado muda: legenda e relatório ficam com o original.

`ler` devolve os trechos na ordem, cada um com o original e o que é dito, e os avisos do que não tem leitura certa.
Regra: o que não estiver previsto aqui é lido do jeito mais provável E vira aviso; nunca é um palpite silencioso."""
import re
from dataclasses import dataclass
from functools import lru_cache

from producao.frases import frases_do_pedido
from producao.pedido import Pedido

_UNIDADES = """zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis
dezessete dezoito dezenove""".split()
_DEZENAS = "x x vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split()
_CENTENAS = "x cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos".split()
_GRUPOS = [None, None, ("milhão", "milhões"), ("bilhão", "bilhões"), ("trilhão", "trilhões")]
_FEMININO = {"um": "uma", "dois": "duas"}


def _ate_mil(n: int, feminino: bool) -> list[str]:
    if n == 100:
        return ["cem"]
    p = []
    if n >= 100:
        c = _CENTENAS[n // 100]
        p.append(c[:-2] + "as" if feminino and n >= 200 else c)
    if (r := n % 100) >= 20:
        p.append(_DEZENAS[r // 10])
        r %= 10
    if r:
        u = _UNIDADES[r]
        p.append(_FEMININO.get(u, u) if feminino else u)
    return p


def cardinal(n: int, feminino: bool = False) -> str:
    """21 → vinte e um; 2017 → dois mil e dezessete; 200 pessoas (feminino) → duzentas."""
    if n == 0:
        return "zero"
    grupos, resto = [], n
    while resto:
        grupos.append(resto % 1000)
        resto //= 1000
    partes = []
    for i in range(len(grupos) - 1, -1, -1):
        if not (g := grupos[i]):
            continue
        dito = " e ".join(_ate_mil(g, feminino and i < 2))  # milhão é sempre masculino
        if i == 1:
            dito = "mil" if g == 1 else f"{dito} mil"
        elif i:
            dito += " " + _GRUPOS[i][g > 1]
        ultimo = not any(grupos[:i])
        partes.append((" e " if ultimo and (g < 100 or g % 100 == 0) else " ") + dito if partes else dito)
    return "".join(partes)


_ORDINAIS = ["", "primeiro segundo terceiro quarto quinto sexto sétimo oitavo nono".split(),
             "décimo vigésimo trigésimo quadragésimo quinquagésimo sexagésimo septuagésimo octogésimo nonagésimo".split()]


def ordinal(n: int, feminino: bool = False) -> str | None:
    if not 1 <= n <= 99:
        return None
    p = ([_ORDINAIS[2][n // 10 - 1]] if n >= 10 else []) + ([_ORDINAIS[1][n % 10 - 1]] if n % 10 else [])
    return " ".join(x[:-1] + "a" if feminino else x for x in p)


# ---- gênero: “21 pessoas” é vinte e uma; “21 cães” é vinte e um
_FUNCIONAIS = frozenset("""a o e ou as os à às ao aos da do das dos de na no nas nos em num numa um uma por pela pelo pelas
pelos para pra pro contra com sem sobre entre até desde como quando enquanto quanto mas nem se que já ainda agora fora
dentro embora segundo conforme apenas antes depois menos mais demais jamais cada só não sim muito pouco tudo nada isso
isto ele ela eles elas nós vocês talvez outra outro após ante são era foi seria estava ficou virou disse deu fica basta
bastou nunca seja""".split())
_INVARIAVEIS = frozenset("""grande grandes simples possível possíveis diferente diferentes importante importantes enorme
enormes recente recentes breve breves principal principais""".split())
_F = frozenset("""foto fotos moto motos mão mãos tribo tribos vez vezes noite noites tarde tardes parte partes mulher
mulheres mãe mães gente nave naves chave chaves arte artes fase fases frase frases base bases tese teses série séries
espécie espécies face faces voz vozes luz luzes cruz cruzes raiz raízes flor flores cor cores dor dores lei leis carne
carnes árvore árvores ponte pontes fonte fontes mente mentes morte mortes semente sementes corrente correntes equipe
equipes rede redes parede paredes região regiões religião religiões razão razões opinião opiniões questão questões reunião
reuniões multidão multidões ave aves gestante gestantes hélice hélices torre torres superfície superfícies classe classes
crise crises análise análises hipótese hipóteses catástrofe catástrofes geração gerações nuvem nuvens viagem viagens
ordem ordens febre febres fome fomes gripe gripes lente lentes mensagem mensagens origem origens pele peles
sede sedes serpente serpentes tempestade tempestades vítima vítimas""".split())
_M = frozenset("""dia dias mapa mapas problema problemas programa programas sistema sistemas planeta planetas clima climas
cinema cinemas tema temas poema poemas grama gramas quilograma quilogramas miligrama miligramas cometa cometas fantasma
fantasmas diagrama diagramas emblema emblemas dilema dilemas teorema teoremas idioma idiomas sintoma sintomas aroma aromas
cromossoma cromossomas pirata piratas atleta atletas colega colegas astronauta astronautas poeta poetas guarda guardas
cão cães pão pães homem homens leão leões bebê bebês mês meses país países chimpanzé chimpanzés participante
participantes paciente pacientes estudante estudantes cliente clientes jovem jovens adolescente adolescentes gigante
gigantes habitante habitantes sobrevivente sobreviventes assistente assistentes filme filmes teste testes mestre mestres
milhar milhares dente dentes elefante elefantes peixe peixes monte montes mililitro grau graus céu céus mar mares lar lares
real reais dólar dólares satélite satélites continente continentes ambiente ambientes acidente acidentes nome nomes
volume volumes nível níveis vulcão vulcões avião aviões caminhão caminhões coração corações irmão irmãos órgão órgãos
grão grãos tubarão tubarões furacão furacões padrão padrões botão botões corpo corpos osso ossos par pares lugar lugares
adulto adultos animal animais sinal sinais hospital hospitais jornal jornais canal canais metal metais
bit bits byte bytes gene genes nervo nervos pé pés rei reis bocejo bocejos""".split())
_ARTIGOS = {**dict.fromkeys("os dos nos aos pelos esses estes".split(), "m"),
            **dict.fromkeys("as das nas às pelas essas estas".split(), "f")}
_MESES = frozenset("janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split())
_ROTULOS = frozenset("""número capítulo versículo página vídeo etapa fase cena parte passo item nível volume episódio série
grupo tipo linha apollo apolo tópico""".split())


def genero(palavra: str, plural: bool) -> str | None:
    """'f', 'm' ou None se não der para saber."""
    p = palavra.lower()
    if p in _F:
        return "f"
    if p in _M:
        return "m"
    if p in _FUNCIONAIS or not p.replace("-", "").isalpha() or plural != p.endswith("s"):
        return None
    s = p.removesuffix("s")
    if re.search(r"(ção|ções|ssão|ssões|nsão|nsões|dade|tude|gem|gen)$", s if not p.endswith("ões") else s + "s"):
        return "f"
    if re.search(r"ista$", s):
        return "m"  # comum de dois: o plural misto é masculino
    return "f" if s.endswith("a") else "m" if s.endswith(("o", "or", "ore")) else None


# ---- vocabulário
_LETRAS = dict(zip("abcdefghijklmnopqrstuvwxyz", """á bê cê dê é éfe gê agá i jota cá éle ême êne ó pê quê érre ésse tê u vê
dáblio xis ípsilon zê""".split()))


def _soletrar(sigla: str) -> str:
    return " ".join(_LETRAS[c] for c in sigla.lower())


_SIGLAS = {"EUA": "Estados Unidos", "NASA": "nasa", "ONU": "onu", "UNESCO": "unesco", "COVID": "covid", "AIDS": "aids",
           "TV": "tevê", "CO2": "cê ó dois", "H2O": "agá dois ó", "COVID-19": "covid dezenove", "OK": "oquei",
           **{s: _soletrar(s) for s in "DNA RNA OMS FBI GPS IA QI HIV BBC".split()}}
_ENFASE = frozenset("""NÃO SIM NUNCA SEMPRE TUDO NADA MUITO MUITA MAIS MENOS SÓ TODO TODA TODOS TODAS ISSO ISTO ELE ELA
VOCÊ SE JÁ NEM ALGUÉM NINGUÉM ANTES DEPOIS AGORA ZERO UM UMA OU EM NO NA DE DO DA AO""".split())
_ABREVIACOES = {"dr.": "doutor", "dra.": "doutora", "sr.": "senhor", "sra.": "senhora", "prof.": "professor",
                "profa.": "professora", "séc.": "século", "a.c.": "antes de Cristo", "d.c.": "depois de Cristo",
                "vs.": "versus", "vs": "versus", "nº": "número", "n.º": "número", "pág.": "página", "e/ou": "e ou",
                "aprox.": "aproximadamente", "etc.": "etcétera", "etc": "etcétera", "&": "e", "+": "mais"}
_UNIDADES_MEDIDA = {  # (singular, plural, gênero)
    "%": ("por cento", "por cento", "m"), "°c": ("grau Celsius", "graus Celsius", "m"),
    "ºc": ("grau Celsius", "graus Celsius", "m"), "°": ("grau", "graus", "m"),
    "km": ("quilômetro", "quilômetros", "m"), "m": ("metro", "metros", "m"), "cm": ("centímetro", "centímetros", "m"),
    "mm": ("milímetro", "milímetros", "m"), "kg": ("quilo", "quilos", "m"), "g": ("grama", "gramas", "m"),
    "mg": ("miligrama", "miligramas", "m"), "l": ("litro", "litros", "m"), "ml": ("mililitro", "mililitros", "m"),
    "km/h": ("quilômetro por hora", "quilômetros por hora", "m"),
    "m/s": ("metro por segundo", "metros por segundo", "m"),
    "km²": ("quilômetro quadrado", "quilômetros quadrados", "m"), "m²": ("metro quadrado", "metros quadrados", "m"),
    "h": ("hora", "horas", "f"), "min": ("minuto", "minutos", "m"), "s": ("segundo", "segundos", "m"),
    "hz": ("hertz", "hertz", "m")}
_MOEDAS = {"r$": ("real", "reais", "centavo", "centavos"), "us$": ("dólar", "dólares", "centavo", "centavos"),
           "€": ("euro", "euros", "centavo", "centavos")}
_LIVROS = frozenset("""gênesis êxodo levítico números deuteronômio josué juízes rute samuel reis crônicas esdras neemias
ester jó salmo salmos provérbios eclesiastes cantares isaías jeremias lamentações ezequiel daniel oseias joel amós obadias
jonas miqueias naum habacuque sofonias ageu zacarias malaquias mateus marcos lucas joão atos romanos coríntios gálatas
efésios filipenses colossenses tessalonicenses timóteo tito filemom hebreus tiago pedro judas apocalipse""".split())
_FRACOES = {"1/3": "um terço", "2/3": "dois terços", "1/4": "um quarto", "3/4": "três quartos"}
_ESCALAS = frozenset("mil milhão milhões bilhão bilhões trilhão trilhões".split())

_NUM = r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?"
_ANTES, _DEPOIS = "\"'“‘«([{¿¡—–", ".,;:!?…\"'”’»)]}—–"
_MEDIDA = "|".join(re.escape(u) for u in sorted(_UNIDADES_MEDIDA, key=len, reverse=True))
_ENORME = re.compile(r"\d{16}|(?:\d\.?){16}|,\d{16}")  # acima de trilhões: dito algarismo por algarismo, com aviso
_NUMERO = re.compile(rf"({_NUM})")
_COM_MEDIDA = re.compile(rf"({_NUM})({_MEDIDA})", re.I)
_FAIXA = re.compile(rf"({_NUM})(%?)[-–]({_NUM})({_MEDIDA})?", re.I)
_HORA = re.compile(r"(\d{1,2})h(\d{2})(?:min)?", re.I)
_RELOGIO = re.compile(r"(\d{1,3}):(\d{2,3})(?:[-–](\d{1,3}))?")
_ROMANO = re.compile(r"(?=[IVXL])(XL|L?X{0,3})(IX|IV|V?I{0,3})")


@dataclass(frozen=True)
class Trecho:
    original: str
    falado: str


@dataclass(frozen=True)
class _Palavra:
    original: str
    antes: str
    nucleo: str
    depois: str


def _separar(texto: str) -> _Palavra:
    n = texto
    if n.lower() in _ABREVIACOES:
        return _Palavra(texto, "", n, "")
    i, f = 0, len(n)
    while i < f and n[i] in _ANTES:
        i += 1
    while f > i and n[f - 1] in _DEPOIS:
        f -= 1
        if f - i < 8 and n[i:f + 1].lower() in _ABREVIACOES:  # “etc.”, “a.C.”: o ponto é da abreviação
            f += 1
            break
    return _Palavra(texto, n[:i], n[i:f], n[f:])


def _inteiro(numero: str) -> tuple[int, str]:
    inteiro, _, decimal = numero.partition(",")
    return int(inteiro.replace(".", "")), decimal


def _dizer(numero: str, feminino: bool) -> str:
    n, decimal = _inteiro(numero)
    dito = cardinal(n, feminino)
    if decimal:
        resto = decimal.lstrip("0")
        zeros = ["zero"] * (len(decimal) - len(resto))
        fim = [cardinal(int(resto))] if resto and len(resto) <= 3 else [_UNIDADES[int(c)] for c in resto]
        dito += " vírgula " + " ".join(zeros + fim)
    return dito


class _Leitor:
    def __init__(self, texto: str):
        self.p = [_separar(t) for t in texto.split()]
        self.minusculas = {p.nucleo.lower() for p in self.p if not p.nucleo.isupper()}
        self.avisos: list[str] = []

    def nucleo(self, i: int) -> str:
        return self.p[i].nucleo if 0 <= i < len(self.p) else ""

    def avisar(self, original: str, motivo: str, dito: str) -> str:
        self.avisos.append(f"“{original}”: {motivo}; a voz vai ler “{dito}”.")
        return dito

    def _genero_do_que_conta(self, i: int, plural: bool) -> str | None:
        """O gênero do que vem depois do número, a partir da palavra i."""
        for _ in range(6):
            if i > 0 and self.p[i - 1].depois.strip("\"'”’»"):
                return None  # “eram 2, pessoas…”: a pontuação separa
            w = self.nucleo(i).lower()
            if not w:
                return None
            if w in _ESCALAS and w != "mil":
                return "m"
            if w in _UNIDADES_MEDIDA:
                return _UNIDADES_MEDIDA[w][2]
            if w in ("dos", "das"):
                return "m" if w == "dos" else "f"
            if w == "de" and self.nucleo(i + 1).lower() in _MESES:
                return "m"
            if w in ("a", "e", "ou", "até") and (m := re.match(_NUM, self.nucleo(i + 1))):
                if resto := self.nucleo(i + 1)[m.end():].lower():
                    return _UNIDADES_MEDIDA[resto][2] if resto in _UNIDADES_MEDIDA else None
                i, plural = i + 2, True
            elif w == "em" and self.nucleo(i + 1).lower() == "cada" and self.nucleo(i + 2).isdecimal():
                n = int(self.nucleo(i + 2))
                i += 3
                g = genero(self.nucleo(i), n > 1)
                return g
            elif w in _INVARIAVEIS or w == "mil":
                i += 1
            else:
                return genero(w, plural)
        return None

    def numero(self, i: int, numero: str, depois: int, original: str) -> str:
        """O número da palavra i; `depois` é onde começa o que ele conta."""
        n, decimal = _inteiro(numero)
        if len(numero) > 1 and numero[0] == "0" and numero[1] != ",":
            return self.avisar(original, "número que começa com zero", " ".join(_UNIDADES[int(c)] for c in numero if c.isdigit()))
        if decimal and not decimal.strip("0"):
            self.avisar(original, "vírgula seguida só de zeros: pode ser ponto de milhar", _dizer(numero, False))
        seguinte = self.nucleo(depois).lower()
        masculino, feminino = _dizer(numero, False), _dizer(numero, True)
        if n == 1 and not decimal and seguinte == "de" and self.nucleo(depois + 1).lower() in _MESES:
            return "primeiro"
        dito = masculino
        # “dois mil e dezessete” e “duas mil e dezessete”: um ano não concorda com o que vem depois.
        ano = re.fullmatch(r"(1[5-9]|20)\d\d", numero) and self.nucleo(i - 1).lower() in (
            "em", "de", "desde", "até", "ano", "anos", "entre", "e", "a", "do", "no", "para")
        if masculino != feminino and not ano:
            g = self._genero_do_que_conta(depois, plural=n != 1 or bool(decimal)) or _ARTIGOS.get(self.nucleo(i - 1).lower())
            if g is None and not decimal and self.nucleo(i - 1).lower() not in _ROTULOS and not re.fullmatch(r"(1[5-9]|20)\d\d", numero):
                return self.avisar(original, "não sei se o que ele conta é masculino ou feminino", masculino)
            dito = feminino if g == "f" else masculino
        # “1.000.000 pessoas” é “um milhão de pessoas”
        if n >= 10 ** 6 and n % 10 ** 6 == 0 and not decimal and not self.p[depois - 1].depois.strip() \
                and seguinte.isalpha() and seguinte not in _FUNCIONAIS:
            dito += " de"
        return dito

    # ---- cada leitura devolve (quantas palavras usou, o que é dito) ou None
    def _dinheiro(self, i: int):
        w = self.nucleo(i)
        m = re.fullmatch(rf"(r\$|us\$|€)({_NUM})?", w, re.I)
        if not m:
            return None
        usadas, numero = (1, m[2]) if m[2] else (2, self.nucleo(i + 1))
        if not re.fullmatch(_NUM, numero):
            return None
        um, varios, centavo, centavos = _MOEDAS[m[1].lower()]
        n, decimal = _inteiro(numero)
        if (escala := self.nucleo(i + usadas).lower()) in _ESCALAS and not self.p[i + usadas - 1].depois:
            de = "" if escala == "mil" else "de "
            return usadas + 1, f"{_dizer(numero, False)} {escala} {de}{varios}"
        if len(decimal) == 2:
            partes = [f"{cardinal(n)} {um if n == 1 else varios}"] if n else []
            if c := int(decimal):
                partes.append(f"{cardinal(c)} {centavo if c == 1 else centavos}")
            return usadas, " e ".join(partes) or f"zero {varios}"
        de = "de " if n >= 10 ** 6 and n % 10 ** 6 == 0 else ""
        return usadas, f"{_dizer(numero, False)} {de}{um if n == 1 and not decimal else varios}"

    def _com_numero(self, i: int):
        w, original = self.nucleo(i), self.p[i].original
        if m := re.fullmatch(rf"([~+−-])({_NUM}.*)", w):
            self.p[i] = _Palavra(original, "", m[2], self.p[i].depois)
            resto = self._com_numero(i)
            if resto:
                return resto[0], {"~": "cerca de ", "+": "mais ", "−": "menos ", "-": "menos "}[m[1]] + resto[1]
            self.p[i] = _Palavra(original, "", w, self.p[i].depois)
            return None
        if _NUMERO.fullmatch(w):
            seguinte = self.nucleo(i + 1)
            if seguinte.lower() in _UNIDADES_MEDIDA and not self.p[i].depois and seguinte not in ("M", "G", "S", "H"):
                if not (seguinte == "°" and self.nucleo(i + 2)):
                    um, varios, g = _UNIDADES_MEDIDA[seguinte.lower()]
                    return 2, f"{_dizer(w, g == 'f')} {um if w == '1' else varios}"
            if w == "1" and seguinte.lower() == "mil":
                return 2, "mil"
            return 1, self.numero(i, w, i + 1, original)
        if m := _COM_MEDIDA.fullmatch(w):
            um, varios, g = _UNIDADES_MEDIDA[m[2].lower()]
            return 1, f"{_dizer(m[1], g == 'f')} {um if m[1] == '1' else varios}"
        if m := _FAIXA.fullmatch(w):
            fim = self.numero(i, m[3], i + 1, original)
            inicio = _dizer(m[1], fim != _dizer(m[3], False) and fim == _dizer(m[3], True))
            if m[4]:
                _, varios, g = _UNIDADES_MEDIDA[m[4].lower()]
                inicio, fim = _dizer(m[1], g == "f"), f"{_dizer(m[3], g == 'f')} {varios}"
            if not m[2] and not m[4] and not (_inteiro(m[1]) < _inteiro(m[3])):
                return 1, self.avisar(original, "não é um intervalo crescente", f"{inicio} a {fim}")
            return 1, f"{inicio} a {fim}"
        if m := _HORA.fullmatch(w):
            h, minutos = int(m[1]), int(m[2])
            return 1, f"{cardinal(h, True)} hora{'s' * (h != 1)}" + (
                f" e {cardinal(minutos)} minuto{'s' * (minutos != 1)}" if minutos else "")
        if m := _RELOGIO.fullmatch(w):
            return 1, self._dois_pontos(i, m)
        if (m := re.fullmatch(r"(\d+)[º°ª]", w)) and (dito := ordinal(int(m[1]), w.endswith("ª"))):
            return 1, dito
        if w in _FRACOES:
            return 1, _FRACOES[w]
        if m := re.fullmatch(r"([A-Z])-?(\d{1,3})", w):
            return 1, f"{_LETRAS[m[1].lower()]} {cardinal(int(m[2]))}"
        return None

    def _dois_pontos(self, i: int, m: re.Match) -> str:
        a, b, c = int(m[1]), int(m[2]), m[3]
        anterior = self.nucleo(i - 1).lower()
        versiculo = f"{cardinal(a)}, {cardinal(b)}" + (f" a {cardinal(int(c))}" if c else "")
        if anterior in _LIVROS:
            return versiculo  # “Jonas 1:17”
        if anterior in ("às", "à", "até", "das", "as") and not c and a < 24 and b < 60 and len(m[2]) == 2:
            return cardinal(a, True) + (f" e {cardinal(b)}" if b else " hora" + "s" * (a != 1))
        return self.avisar(self.p[i].original, "pode ser hora, placar ou capítulo e versículo", versiculo)

    def _palavra(self, i: int):
        p = self.p[i]
        w = p.nucleo
        if not w:
            return 1, ""
        if w.lower() in _ABREVIACOES:
            fim = "." if w.endswith(".") and i == len(self.p) - 1 and not re.search(r"[.!?…]", p.depois) else ""
            return 1, _ABREVIACOES[w.lower()] + fim
        if w in _SIGLAS:
            return 1, _SIGLAS[w]
        if self.nucleo(i - 1).lower() in ("século", "séculos", "séc.") and (m := _ROMANO.fullmatch(w)):
            valor = {"I": 1, "V": 5, "X": 10, "L": 50}
            n = sum(-valor[a] if valor[a] < valor.get(b, 0) else valor[a] for a, b in zip(w, w[1:] + " "))
            return 1, cardinal(n)
        if len(w) == 1 and w.isupper() and w not in "AEOÉÀÓ" and w.lower() in _LETRAS:
            return 1, _LETRAS[w.lower()]  # “vitamina C”
        if re.fullmatch(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", w):
            letras = w.replace("-", "")
            if len(letras) > 1 and letras.isupper() and w not in _ENFASE:
                if w.lower() in self.minusculas:  # “O MAR é o mar”: ênfase, não sigla
                    return 1, w
                return 1, self.avisar(w, "sigla que não conheço", w)
            return 1, w
        return None

    def ler(self) -> list[Trecho]:
        saida, i = [], 0
        while i < len(self.p):
            if _ENORME.search(self.nucleo(i)):
                achado = 1, self._desconhecido(i)
            else:
                achado = self._dinheiro(i) or self._com_numero(i) or self._palavra(i) or (1, self._desconhecido(i))
            usadas, dito = achado
            grupo = self.p[i:i + usadas]
            tem_fala = dito or not grupo[0].nucleo  # travessão solto continua: marca a pausa
            saida.append(Trecho(" ".join(p.original for p in grupo),
                                (grupo[0].antes + dito + grupo[-1].depois) if tem_fala else ""))
            i += usadas
        return saida

    def _desconhecido(self, i: int) -> str:
        """Lê o que der (palavras e números) e avisa."""
        w = self.p[i].nucleo
        pedacos = re.findall(r"\d+|[^\W\d_]+", w)
        dito = " ".join(" ".join(_UNIDADES[int(c)] for c in x) if x.isdecimal() and len(x) > 15 else
                        cardinal(int(x)) if x.isdecimal() else x for x in pedacos)
        if not dito:
            self.avisos.append(f"“{w}”: símbolo que não sei ler; a voz não vai dizer nada nesse ponto.")
            return ""
        return self.avisar(w, "não sei ler", dito)


@lru_cache(4096)
def ler(texto: str) -> tuple[list[Trecho], list[str]]:
    leitor = _Leitor(texto)
    return leitor.ler(), leitor.avisos


def falado(texto: str) -> str:
    return " ".join(t.falado for t in ler(texto)[0] if t.falado)


def contar_palavras(dito: str) -> int:
    return len(limpar(dito).split())


def limpar(texto: str) -> str:
    """Só as palavras, em minúsculas. Os ouvintes recebem e comparam o texto assim."""
    return " ".join(re.sub(r"[^\w\s]", " ", texto.lower()).split())


def tempos_do_original(texto: str, tempos: list[list[float]]) -> list[list]:
    """[[original, início, fim]] a partir dos tempos de cada palavra dita: “45” fica com os de “quarenta e cinco”."""
    saida, i, solto = [], 0, ""
    for t in ler(texto)[0]:
        n = contar_palavras(t.falado)
        if not n:  # símbolo sem fala: vai junto com o vizinho
            if saida:
                saida[-1][0] += " " + t.original
            else:
                solto += t.original + " "
            continue
        saida.append([solto + t.original, tempos[i][0], tempos[i + n - 1][1]])
        i, solto = i + n, ""
    if i != len(tempos):
        raise ValueError("os tempos não correspondem às palavras ditas")
    return saida


def avisos_de_leitura(pedido: Pedido) -> list[str]:
    return [f"Frase {n}: {aviso}" for n, (texto, _) in enumerate(frases_do_pedido(pedido), 1) for aviso in ler(texto)[1]]
