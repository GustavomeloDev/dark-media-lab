"""Montagem de verdade: imagem com movimento lento, título, legenda e aviso, no estilo aprovado no vídeo 2.

O texto é desenhado como imagem, com o Pillow; nada do pedido entra em filtro ou comando do ffmpeg.
O Pillow só é importado dentro das funções: a fila não depende dele."""
import array
import json
import math
import os
import re
import subprocess
import sys
import unicodedata
import wave
from functools import lru_cache
from pathlib import Path

from producao import midia
from producao.processos import morrer_com_o_pai

L, A, FPS = 1080, 1920, 30
VERSAO = 2  # aumente ao mudar o que aparece ou o som: os vídeos são montados de novo, sem refazer voz nem imagem
FONTES = Path(__file__).resolve().parents[1] / "fontes"
SHA256 = {"Inter-ExtraBold.otf": "2012ceaf1470372c415f95c00495a1ad1ebdcd1cd6a6225808f011d459a9b12a",
          "Inter-Bold.otf": "00fd6f4691ee8884a33b46bf45851b341927c37c30064f558e1befb242971c49"}
FORTE, MEDIA = SHA256
AVISO_IA = "Cena ilustrativa criada por IA"
AMARELO, BRANCO, PRETO = (255, 214, 64), (255, 255, 255), (0, 0, 0)

# Posições do vídeo 2, aprovadas pelo usuário. Todo texto fica dentro de ZONA (esquerda, cima, direita, baixo): os 192 px
# da direita deixam livre a coluna de botões do Shorts e valem dos dois lados, para o texto ficar no centro da tela.
ZONA = (192, 240, 888, 1470)
LARGURA = ZONA[2] - ZONA[0]
TITULO, DETALHE, LEGENDA, AVISO = (92, 60), (40, 34), (76, 36), 32  # tamanhos (maior, menor)
CONTORNO = {"titulo": 8, "detalhe": 5, "legenda": 9, "aviso": 4}
MEIO_TITULO, MEIO_LEGENDA, MEIO_AVISO = 300, 1360, 1440  # do título, o meio da primeira linha; a segunda vem abaixo
RESPIRO = 16  # entre o título e o detalhe
CARTAO = (300, 1000)  # sem imagem, título e detalhe ocupam o centro

# O som de narracao-video-3.mp3: pontas aparadas, mesma força em cada frase e a mesma pausa.
ANTES, DEPOIS, PAUSA, PAUSA_PERGUNTA, COMECO, FINAL = 0.06, 0.14, 0.45, 0.35, 0.1, 0.3
FORCA, VOLUME, PICO = 0.07, -14, -1.5  # RMS de cada frase; volume (LUFS) e pico (dBTP) do vídeo
CORTE = 0.12  # a imagem troca um pouco antes da fala
ADIANTA, SEGURA = 0.05, 0.6  # a legenda entra um pouco antes da palavra e fica até a próxima, no máximo isto
ZOOM, ZOOM_S = 0.13, 0.018  # aproximação total e por segundo: cena curta não anda mais rápido


# ---- texto
@lru_cache(None)
def fonte(nome: str, tamanho: int):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONTES / nome), tamanho, layout_engine=ImageFont.Layout.BASIC)


def largura(texto: str, nome: str, tamanho: int) -> float:
    return fonte(nome, tamanho).getlength(texto)


@lru_cache(None)
def _desenha(c: str) -> bool:
    def forma(x):
        m = fonte(FORTE, 40).getmask(x)
        return m.size, bytes(m)
    return c.isspace() or forma(c) != forma("\uffff")


def limpar(texto: str) -> tuple[str, list[str]]:
    """Tira o que a fonte não desenha, como emoji. Devolve o texto em uma linha e o que saiu."""
    fica, sai = [], []
    for c in unicodedata.normalize("NFC", texto):
        if unicodedata.category(c) == "Cf" or "\ufe00" <= c <= "\ufe0f":
            continue  # invisíveis, em geral restos de emoji
        (fica if _desenha(c) else sai).append(c)
    return " ".join("".join(fica).split()), [c if c.isprintable() else f"U+{ord(c):04X}" for c in dict.fromkeys(sai)]


def _linhas(palavras: list[str], nome: str, tamanho: int, limite: float) -> list[str] | None:
    linhas = []
    for p in palavras:
        if largura(p, nome, tamanho) > limite:
            return None
        if linhas and largura(f"{linhas[-1]} {p}", nome, tamanho) <= limite:
            linhas[-1] += f" {p}"
        else:
            linhas.append(p)
    return linhas


def encaixar(texto: str, nome: str, tamanhos: tuple[int, int], linhas: int, limite: float) -> tuple[list[str], int] | None:
    """O maior tamanho em que o texto cabe, com linhas de comprimento parecido. None se não couber nem no menor."""
    palavras = texto.split()
    for tamanho in range(tamanhos[0], tamanhos[1] - 1, -2):
        melhor = _linhas(palavras, nome, tamanho, limite)
        if melhor and len(melhor) <= linhas:
            aperto = limite
            while (aperto := aperto - 10) > 0 and (t := _linhas(palavras, nome, tamanho, aperto)) and len(t) == len(melhor):
                melhor = t
            return melhor, tamanho
    return None


def escrever(desenho, texto: str, y: float, nome: str, tamanho: int, cor, contorno: int) -> None:
    desenho.text((L / 2, y), texto, font=fonte(nome, tamanho), anchor="mm", fill=cor, stroke_width=contorno,
                 stroke_fill=PRETO)


def texto_da_cena(tela: str, com_imagem: bool):
    """Título, detalhe e aviso de IA, em fundo transparente, e os avisos para o relatório."""
    from PIL import Image, ImageDraw
    camada, avisos = Image.new("RGBA", (L, A)), []
    desenho = ImageDraw.Draw(camada)
    limpas = [limpar(x) for x in tela.splitlines()]
    if fora := dict.fromkeys(c for _, sai in limpas for c in sai):
        avisos.append(f"texto na tela: retirado o que a fonte não desenha: {' '.join(fora)}")
    textos = [t for t, _ in limpas if t]
    blocos = []
    for papel, texto, nome, tamanhos, cor, folga, maximo in (
            ("titulo", textos[0] if textos else "", FORTE, TITULO, AMARELO, 1.15, 2 if com_imagem else 5),
            ("detalhe", " ".join(textos[1:]), MEDIA, DETALHE, BRANCO, 1.25, 2 if com_imagem else 6)):
        if not texto:
            continue
        if cabe := encaixar(texto, nome, tamanhos, maximo, LARGURA - 2 * CONTORNO[papel]):
            blocos += [(linha, nome, cabe[1], cor, CONTORNO[papel], cabe[1] * folga) for linha in cabe[0]]
        else:
            avisos.append(f"{'título' if papel == 'titulo' else 'detalhe'} não coube em {maximo} linhas, nem no menor "
                          f"tamanho, e não foi mostrado: “{texto}”. Encurte-o no aplicativo.")
    altura = sum(b[-1] for b in blocos)
    y = MEIO_TITULO - (blocos[0][-1] / 2 if blocos else 0) if com_imagem else (CARTAO[0] + CARTAO[1] - altura) / 2
    for i, (texto, nome, tamanho, cor, contorno, passo) in enumerate(blocos):
        if i and nome != blocos[i - 1][1]:
            y += RESPIRO
        escrever(desenho, texto, y + passo / 2, nome, tamanho, cor, contorno)
        y += passo
    if com_imagem:  # vale para toda imagem gerada; nada no pedido muda isto
        escrever(desenho, AVISO_IA, MEIO_AVISO, MEDIA, AVISO, BRANCO, CONTORNO["aviso"])
    return camada, avisos


@lru_cache(1)
def _sombra():
    """Escurece de leve atrás do título e da legenda, para o texto ser lido em imagem clara."""
    from PIL import Image
    alfa = Image.new("L", (1, A))
    alfa.putdata([round(255 * min(0.7, 0.55 * max(0, 1 - y / 720) + 0.28 * max(0, 1 - abs(y - (MEIO_LEGENDA + MEIO_AVISO) / 2) / 260)))
                  for y in range(A)])
    sombra = Image.new("RGBA", (L, A))
    sombra.putalpha(alfa.resize((L, A)))
    return sombra


# ---- legenda
def _palavras(texto: str) -> int:
    return sum(any(c.isalnum() for c in p) for p in texto.split())


def _pedacos(palavras: list, avisos: list[str]) -> list[list]:
    """[[texto, início, fim]] prontos para agrupar: sem emoji, com até 4 palavras cada e nenhum largo demais."""
    limite, saida = LARGURA - 2 * CONTORNO["legenda"], []
    for original, inicio, fim in palavras:
        texto, fora = limpar(original)
        if fora:
            avisos.append(f"legenda: retirado o que a fonte não desenha: {' '.join(fora)}")
        partes, atual = [], []
        for p in texto.split():
            if atual and _palavras(" ".join([*atual, p])) > 4:
                partes.append(" ".join(atual))
                atual = []
            atual.append(p)
        partes += [" ".join(atual)] if atual else []
        finais = []
        for p in partes:
            if largura(p, FORTE, LEGENDA[1]) > limite and " " in p:
                finais += p.split()
            else:
                finais.append(p)
        for i, p in enumerate(finais):
            if largura(p, FORTE, LEGENDA[1]) > limite:  # nem uma palavra só: em partes seguidas, sem perder letra
                avisos.append(f"legenda: “{p}” não coube e apareceu em partes")
                n = 1
                while any(largura(x, FORTE, LEGENDA[1]) > limite for x in _iguais(p, n)):
                    n += 1
                finais[i] = _iguais(p, n)
            else:
                finais[i] = [p]
        finais = [x for grupo in finais for x in grupo]
        total, antes = sum(map(len, finais)), 0
        for p in finais:  # o tempo da palavra é dividido pelo tamanho de cada parte
            saida.append([p, inicio + (fim - inicio) * antes / total, inicio + (fim - inicio) * (antes + len(p)) / total])
            antes += len(p)
    return saida


def _iguais(texto: str, n: int) -> list[str]:
    passo = math.ceil(len(texto) / n)
    return [texto[i:i + passo] for i in range(0, len(texto), passo)]


def agrupar(palavras: list, avisos: list[str]) -> list[list]:
    """Legendas de uma frase, com até 4 palavras. Prefere trocar na pontuação e não termina em “de”, “a”, “um”."""
    itens = _pedacos(palavras, avisos)
    limite, melhor = LARGURA - 2 * CONTORNO["legenda"], [(0.0, 0)]
    for fim in range(1, len(itens) + 1):
        opcoes = []
        for inicio in range(fim - 1, max(-1, fim - 9), -1):
            texto = " ".join(i[0] for i in itens[inicio:fim])
            ocupa = largura(texto, FORTE, LEGENDA[0]) / limite
            if inicio < fim - 1 and (ocupa > 1 or _palavras(texto) > 4):
                break
            custo = 0.3 + (1 - min(1, ocupa)) ** 2
            custo += 0.6 * sum(bool(re.search(r"[,;:.!?…]\W*$", i[0])) for i in itens[inicio:fim - 1])
            if fim < len(itens) and re.fullmatch(r"[^\W\d_]{1,3}", itens[fim - 1][0]):
                custo += 0.5
            if itens[fim - 1][2] - itens[inicio][1] < 0.35:
                custo += 0.4
            opcoes.append((melhor[inicio][0] + custo, inicio))
        melhor.append(min(opcoes))
    saida, fim = [], len(itens)
    while fim:
        inicio = melhor[fim][1]
        saida.append([" ".join(i[0] for i in itens[inicio:fim]), itens[inicio][1], itens[fim - 1][2]])
        fim = inicio
    return saida[::-1]


def legendas(frases: list[dict], zeros: list[float], cortes: list[int], avisos: list[str]) -> list[list]:
    """[[texto, primeiro quadro, quadro em que sai]], sem uma cobrir a outra nem passar para a cena seguinte."""
    lista = []
    for n, (f, zero) in enumerate(zip(frases, zeros, strict=True), 1):
        novos = []
        for texto, a, b in agrupar([[p, zero + a, zero + b] for p, a, b in f["palavras"]], novos):
            lista.append([texto, round((a - ADIANTA) * FPS), round((b + SEGURA) * FPS), cortes[f["cena"]],
                          cortes[f["cena"] + 1]])
        avisos += [f"Frase {n}: {a}" for a in dict.fromkeys(novos)]
    saida = []
    for i, (texto, entra, sai, cena, fim) in enumerate(lista):
        entra = max(entra, cena, saida[-1][2] if saida else 0)
        sai = min(sai, fim, lista[i + 1][1] if i + 1 < len(lista) else fim)
        saida.append([texto, entra, max(sai, entra + 1)])
    return saida


@lru_cache(8)
def _camada_legenda(texto: str):
    """A legenda já recortada, e onde colar."""
    from PIL import Image, ImageDraw
    tamanho, limite = LEGENDA[0], LARGURA - 2 * CONTORNO["legenda"]
    while tamanho > LEGENDA[1] and largura(texto, FORTE, tamanho) > limite:
        tamanho -= 2
    camada = Image.new("RGBA", (L, A))
    escrever(ImageDraw.Draw(camada), texto, MEIO_LEGENDA, FORTE, tamanho, BRANCO, CONTORNO["legenda"])
    caixa = camada.getbbox()
    return camada.crop(caixa), caixa


# ---- som
def juntar_som(frases: list[dict], destino: Path) -> tuple[list[list[float]], int]:
    """Grava a narração. Devolve [início, fim, zero] de cada frase e o total de quadros do vídeo. `zero` é onde estaria
    o começo do áudio da frase se as pontas não fossem aparadas: os tempos das palavras contam a partir dali."""
    som, tempos, taxa = array.array("h"), [], None
    for f in frases:
        with wave.open(f["audio"]) as w:
            formato = (w.getframerate(), w.getnchannels(), w.getsampwidth())
            fala = array.array("h", w.readframes(w.getnframes()))
        if sys.byteorder == "big":
            fala.byteswap()
        if taxa is None:
            taxa = formato[0]
            som.extend(bytes(round(COMECO * taxa)))
        if formato != (taxa, 1, 2):
            raise midia.MidiaInvalida("o áudio de uma frase não está no formato esperado")
        de = max(0, round((f["palavras"][0][1] - ANTES) * taxa))
        ate = min(len(fala), round((f["palavras"][-1][2] + DEPOIS) * taxa))
        fala = fala[de:ate]
        if not fala:
            raise midia.MidiaInvalida("o áudio de uma frase ficou vazio")
        pico = max(1, max(fala), -min(fala))
        ganho = min(FORCA * 32768 / max(1.0, math.sqrt(sum(x * x for x in fala) / len(fala))), 0.95 * 32767 / pico)
        fala = array.array("h", (round(x * ganho) for x in fala))
        entra, sai = min(round(0.01 * taxa), len(fala)), min(round(0.03 * taxa), len(fala))
        for i in range(entra):  # sem estalo nas pontas aparadas
            fala[i] = round(fala[i] * i / entra)
        for i in range(sai):
            fala[-1 - i] = round(fala[-1 - i] * i / sai)
        tempos.append([len(som) / taxa, (len(som) + len(fala)) / taxa, (len(som) - de) / taxa])
        som += fala
        som.extend(bytes(round((PAUSA_PERGUNTA if f["texto"].rstrip("\"'”’»)] ").endswith("?") else PAUSA) * taxa)))
    quadros = math.ceil((len(som) / taxa + FINAL) * FPS)
    som.extend(bytes(math.ceil(quadros * taxa / FPS) - len(som)))
    if sys.byteorder == "big":
        som.byteswap()
    with wave.open(str(destino), "wb") as w:
        w.setparams((1, 2, taxa, 0, "NONE", None))
        w.writeframes(som.tobytes())
    return tempos, quadros


def _filtro_volume(som: Path) -> str:
    """Duas passadas: a primeira mede, a segunda aplica o mesmo ganho ao vídeo todo, sem estourar."""
    base = f"loudnorm=I={VOLUME}:TP={PICO}:LRA=11"
    texto = midia.ffmpeg_mensagens("-i", str(som), "-af", f"{base}:print_format=json", "-f", "null", os.devnull)
    if not (achado := re.search(r"\{[^{}]*\}\s*$", texto)):
        raise midia.MidiaInvalida("ffmpeg falhou: não mediu o volume da narração")
    medido = json.loads(achado[0])
    if not -70 < float(medido["input_i"]) <= 0:
        return "anull"  # silêncio, ou curto demais para medir
    return base + "".join(f":measured_{a}={float(medido[b])}" for a, b in (
        ("I", "input_i"), ("TP", "input_tp"), ("LRA", "input_lra"), ("thresh", "input_thresh"))) \
        + f":offset={float(medido['target_offset'])}:linear=true"


# ---- imagem
class Quadros:
    """Desenha qualquer quadro do vídeo."""

    def __init__(self, cenas: list[dict], cortes: list[int], legendas_: list[list]):
        self.cenas, self.cortes, self.legendas = cenas, cortes, legendas_
        self._cena = lru_cache(2)(self._carregar)

    def _carregar(self, i: int):
        from PIL import Image
        cena = self.cenas[i]
        if cena["imagem"]:
            with Image.open(cena["imagem"]) as im:
                fundo = im.convert("RGB")
        else:  # cartão
            from PIL import ImageOps
            fundo = ImageOps.colorize(Image.linear_gradient("L").resize((270, 480)), (34, 40, 64), (10, 12, 22))
        frente = Image.alpha_composite(_sombra(), texto_da_cena(cena["tela"], bool(cena["imagem"]))[0])
        return fundo, frente

    def cena_do(self, k: int) -> int:
        return max(i for i in range(len(self.cenas)) if self.cortes[i] <= k)

    def quadro(self, k: int):
        from PIL import Image
        i = self.cena_do(k)
        fundo, frente = self._cena(i)
        dura = self.cortes[i + 1] - self.cortes[i]
        parte, total = (k - self.cortes[i]) / dura, min(ZOOM, ZOOM_S * dura / FPS)
        zoom = 1.02 + total * (parte if i % 2 == 0 else 1 - parte)  # uma cena aproxima, a outra afasta
        w, h = fundo.size
        escala = min(w / L, h / A) / zoom  # preenche a tela; o que sobra da imagem fica fora, sem esticar
        x, y = (w - L * escala) / 2, (h - A * escala) / 2
        saida = fundo.transform((L, A), Image.Transform.AFFINE, (escala, 0, x, 0, escala, y), Image.Resampling.BICUBIC)
        saida.paste(frente, (0, 0), frente)
        for texto, entra, sai in self.legendas:
            if entra <= k < sai:
                camada, caixa = _camada_legenda(texto)
                saida.paste(camada, caixa[:2], camada)
        return saida


def _codificar(quadros: Quadros, trecho: tuple[int, int, str]) -> None:
    de, ate, destino = trecho
    cor = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    args = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{A}",
            "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", *cor,
            "-c:v", "libx264", "-threads", "1", "-preset", "veryfast", "-crf", "20", destino]
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for k in range(de, ate):
            p.stdin.write(quadros.quadro(k).tobytes())
    except BrokenPipeError:
        pass  # o ffmpeg parou antes: o motivo está no erro dele
    midia.conferir_saida("ffmpeg", p)


def _ligar(quadros: Quadros) -> None:
    global _quadros
    _quadros = quadros
    morrer_com_o_pai()


def _trabalhar(trecho) -> None:
    _codificar(_quadros, trecho)


def folha(quadros: Quadros, destino: Path) -> None:
    """Um quadro por cena, do meio dela, com o número em cima."""
    from PIL import Image, ImageDraw
    n = len(quadros.cenas)
    colunas = max(min(n, 4), math.ceil(math.sqrt(n / 2)))
    largura_, altura = 360, 640
    while colunas * (largura_ + 16) > 16000:
        largura_, altura = largura_ // 2, altura // 2
    fundo = Image.new("RGB", (colunas * (largura_ + 16) + 16, math.ceil(n / colunas) * (altura + 60) + 16), "white")
    desenho = ImageDraw.Draw(fundo)
    for i in range(n):
        x, y = 16 + i % colunas * (largura_ + 16), i // colunas * (altura + 60)
        k = (quadros.cortes[i] + quadros.cortes[i + 1]) // 2
        s = quadros.cortes[i] / FPS
        rotulo = f"Cena {i + 1} · {int(s // 60)}:{int(s % 60):02d}" + ("" if quadros.cenas[i]["imagem"] else " · cartão")
        desenho.text((x, y + 38), rotulo, font=fonte(MEDIA, 28), anchor="lm", fill="black")
        fundo.paste(quadros.quadro(k).resize((largura_, altura), Image.Resampling.LANCZOS), (x, y + 60))
    fundo.save(destino, format="JPEG", quality=88)


# ---- tudo
def montar(plano: dict, destino: Path) -> dict:
    """Grava o MP4 em `destino` e a folha de cenas ao lado. Os arquivos provisórios também ficam ao lado dele."""
    frases, cenas = plano["frases"], plano["cenas"]
    som = destino.with_suffix(".wav")
    tempos, total = juntar_som(frases, som)
    inicio = {}
    for f, t in zip(frases, tempos):
        inicio.setdefault(f["cena"], t[0])
    cortes = [0] + [round((inicio[i] - CORTE) * FPS) for i in range(1, len(cenas))] + [total]
    avisos = [f"Cena {i}: {a}" for i, c in enumerate(cenas, 1) for a in texto_da_cena(c["tela"], bool(c["imagem"]))[1]]
    textos = legendas(frases, [t[2] for t in tempos], cortes, avisos)
    quadros = Quadros(cenas, cortes, textos)

    import multiprocessing  # aqui, e não em cima: só o processo da montagem precisa
    from concurrent.futures.process import BrokenProcessPool, ProcessPoolExecutor
    nucleos = os.cpu_count() or 1
    partes = max(1, min(2 * nucleos, total // FPS))
    limites = [total * i // partes for i in range(partes + 1)]
    trechos = [(limites[i], limites[i + 1], str(destino.with_suffix(f".{i}.mp4"))) for i in range(partes)]
    try:
        with ProcessPoolExecutor(min(nucleos, partes), multiprocessing.get_context("fork"), _ligar, (quadros,)) as grupo:
            list(grupo.map(_trabalhar, trechos))
    except BrokenProcessPool:
        raise midia.MidiaInvalida("um processo da montagem foi encerrado pelo sistema, provavelmente por falta de memória") from None
    lista = destino.with_suffix(".txt")
    lista.write_text("".join(f"file '{Path(t[2]).name}'\n" for t in trechos), encoding="utf-8")
    midia.ffmpeg("-f", "concat", "-i", str(lista), "-i", str(som), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                 "-af", _filtro_volume(som), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
                 str(destino))
    folha_ = destino.with_suffix(".jpg")
    folha(quadros, folha_)
    return {"quadros": total, "duracao_s": round(total / FPS, 2), "frases": [[round(x, 3) for x in t] for t in tempos],
            "cenas": [round(c / FPS, 2) for c in cortes[:-1]], "avisos": avisos, "folha": str(folha_),
            "legendas": [[t, round(a / FPS, 2), round(b / FPS, 2)] for t, a, b in textos]}
