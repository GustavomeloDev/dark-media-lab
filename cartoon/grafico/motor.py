"""Motor do estilo gráfico: números grandes, aparelhos simples e carimbos, desenhados em Python com Pillow.

Cada vídeo tem um filme.py com quadro(t), que devolve uma imagem, e EVENTOS, os efeitos sonoros [(segundo, nome)].
Só Shorts: 1080x1920, 30 quadros por segundo.
"""
import json, math, os
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
G = (14, 84, 63); P = (247, 241, 230); C = (240, 90, 60); K = (20, 33, 28); M = (159, 208, 184)  # verde, creme, coral, tinta, verde claro
AQUI = os.path.dirname(os.path.abspath(__file__))

def tempos():
    """Falas com início, fim e legendas: [{'ini', 'fim', 'leg': [(a, b, texto)]}]"""
    T = []
    for l in json.load(open(os.environ['SAIDA_VIDEO'] + '/tempos.json', encoding='utf8')):
        p = l['leg'].split('|'); w = [len(x) + 3 for x in p]; t = l['t0']; d = l['t1'] - l['t0']; leg = []
        for x, k in zip(p, w):
            e = t + d * k / sum(w); leg.append((t, e, x)); t = e
        T.append(dict(ini=l['t0'], fim=l['t1'], leg=leg))
    return T

@lru_cache(None)
def F(px, w=800): return ImageFont.truetype(f'{AQUI}/fontes/bricolage-grotesque-latin-{w}-normal.ttf', px)
def clamp(x): return max(0., min(1., x))
def prog(t, a, d): return clamp((t - a) / d)
def suave(x): return 1 - (1 - x) ** 3
def pulo(x): return 0 if x <= 0 else 1 if x >= 1 else 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2
def entra(q): return pulo(.12 + .88 * prog(q, 0, .35))
def texto(d, xy, s, px, cor=P, w=800, anc='mm'): d.text(xy, s, font=F(px, w), fill=cor, anchor=anc)

@lru_cache(64)
def carimbo(s, px, cor=C, rot=4):
    f = F(px); w = int(f.getlength(s)) + int(px * 1.5); h = int(px * 2.1)
    im = Image.new('RGBA', (w * 2, h * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), px * .8, fill=cor + (255,)); d.text((w, h), s, font=F(px * 2), fill=P, anchor='mm')
    return im.rotate(rot, expand=True, resample=Image.BICUBIC)

def cola(im, sp, cx, cy, esc):
    """Cola uma forma desenhada em 2x, centrada em (cx, cy)."""
    if esc <= .02: return
    s = sp.resize((max(1, int(sp.width / 2 * esc)), max(1, int(sp.height / 2 * esc))), Image.BILINEAR)
    im.paste(s, (int(cx - s.width / 2), int(cy - s.height / 2)), s)

@lru_cache(64)
def forma(nome, cor=P, fundo=G, luz=C):
    im = Image.new('RGBA', (1400, 1000), (0, 0, 0, 0)); d = ImageDraw.Draw(im); a = lambda c: c + (255,); r = d.rounded_rectangle
    if nome == 'tv':
        r((120, 60, 1280, 760), 50, fill=a(cor)); r((165, 105, 1235, 690), 24, fill=a(K)); d.rectangle((640, 760, 760, 860), fill=a(cor)); r((430, 850, 970, 905), 24, fill=a(cor)); d.ellipse((1170, 708, 1205, 743), fill=a(luz))
    elif nome == 'console':
        r((560, 80, 840, 800), 70, fill=a(cor)); r((655, 80, 745, 800), 20, fill=a(K)); r((470, 800, 930, 860), 28, fill=a(cor)); d.ellipse((682, 690, 718, 726), fill=a(luz))
    elif nome == 'deco':
        r((150, 320, 1250, 640), 50, fill=a(cor)); r((210, 390, 800, 560), 20, fill=a(K)); d.text((505, 475), '--:--', font=F(130), fill=a(luz), anchor='mm')
        d.ellipse((1080, 430, 1170, 520), outline=a(K), width=14); d.rectangle((1118, 410, 1132, 470), fill=a(K)); d.rectangle((260, 640, 360, 680), fill=a(cor)); d.rectangle((1040, 640, 1140, 680), fill=a(cor))
    elif nome == 'tomada':
        r((350, 150, 1050, 850), 110, fill=a(cor)); r((440, 300, 960, 700), 200, fill=a(K))
        for x in (560, 700, 840): d.ellipse((x - 42, 458, x + 42, 542), fill=a(fundo))
    elif nome == 'plugue':
        d.line((700, 0, 700, 420), fill=a(K), width=44); r((470, 380, 930, 700), 90, fill=a(cor))
        for x in (560, 700, 840): r((x - 24, 690, x + 24, 860), 20, fill=a(M))
    elif nome == 'casa':
        d.polygon([(700, 60), (1240, 470), (160, 470)], fill=a(cor)); r((270, 430, 1130, 920), 30, fill=a(cor)); r((600, 620, 800, 920), 20, fill=a(K))
        for x in (370, 880): r((x, 560, x + 150, 710), 16, fill=a(luz))
    else: raise ValueError(f'forma desconhecida: {nome}')
    return im

def legenda(d, T, t, faixa=None):
    """faixa: cor da barra atrás da legenda; só aparece quando há texto"""
    for f in T:
        for a, b, s in f['leg']:
            if a <= t < b:
                px = 86
                while F(px).getlength(s) > 940: px -= 4
                if faixa: d.rounded_rectangle((40, 1310, 1040, 1480), 36, fill=faixa)
                texto(d, (W / 2, 1395), s, px, P)

def fonte(d, s, cor=M):
    """De onde veio o número: sempre na tela."""
    if s: texto(d, (W / 2, 1545), s, 37, cor, 700)
