"""Trilha leve e efeitos do estilo gráfico, feitos por código.  Uso: som.py filme.py narracao.wav saida.wav duracao"""
import os, sys
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rodar import carrega
SR = 48000; D = float(sys.argv[4]); n = int(D * SR); v, sr = sf.read(sys.argv[2]); v = np.interp(np.arange(n) / SR, np.arange(len(v)) / sr, v, right=0); v *= .9 / (abs(v).max() or 1)
rng = np.random.default_rng(4); mus = np.zeros(n + SR); fx = np.zeros(n + SR)
def por(b, t, s, g):
    i = max(0, int(t * SR)); e = min(len(b), i + len(s))
    if e > i: b[i:e] += s[:e - i] * g
def tt(d): return np.arange(int(d * SR)) / SR
def nota(m, d=.5): x = tt(d); f = 440 * 2 ** ((m - 69) / 12); return (np.sin(2 * np.pi * f * x) + .35 * np.sin(4 * np.pi * f * x)) * np.exp(-6 * x) * np.minimum(1, x / .004)
def baixo(m): x = tt(.4); f = 440 * 2 ** ((m - 69) / 12); return np.sin(2 * np.pi * f * x) * np.exp(-5 * x) * np.minimum(1, x / .006)
def pop(): x = tt(.13); return np.sin(2 * np.pi * (300 + 500 * np.exp(-x * 30)) * x) * np.exp(-28 * x)
def carimbo(): x = tt(.25); return np.sin(2 * np.pi * 75 * x) * np.exp(-18 * x) + .4 * rng.standard_normal(len(x)) * np.exp(-60 * x)
def moeda(): x = tt(.5); return (np.sin(2 * np.pi * 1568 * x) + np.sin(2 * np.pi * 2093 * np.maximum(0, x - .07))) * np.exp(-9 * x)
EFEITOS = dict(pop=pop, carimbo=carimbo, moeda=moeda)
B = 60 / 104; AC = [(48, [64, 67, 72]), (45, [64, 69, 72]), (41, [65, 69, 72]), (43, [62, 67, 71])]
for k in range(int(D / B)):
    b, c = AC[(k // 4) % 4]; por(mus, k * B, baixo(b if k % 2 == 0 else b + 7), .5); por(mus, (k + .5) * B, nota(c[k % 3]), .22)
for t, e in carrega(sys.argv[1]).EVENTOS: por(fx, t, EFEITOS[e](), .35)
env = np.convolve(np.abs(v), np.ones(4800) / 4800, 'same'); duck = 1 - .7 * np.clip(env / .05, 0, 1)
m = v * .85 + mus[:n] * .16 * duck + fx[:n] * .5; f = int(.3 * SR); m[-f:] *= np.linspace(1, 0, f); sf.write(sys.argv[3], m * .9 / np.abs(m).max(), SR)
