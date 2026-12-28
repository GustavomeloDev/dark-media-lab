"""Narração do vídeo: lê video.json e grava narracao.wav, tempos.json e legendas.h.  Uso: voz.py video.json pasta-de-saida

Cada fala tem o texto falado (escrito como se pronuncia), as legendas separadas por | e a pausa depois dela, em segundos.
"""
import json, os, sys
import numpy as np, soundfile as sf
from kokoro_onnx import Kokoro

def legendas(tempos):
    """Divide o tempo da fala entre as legendas pelo tamanho do texto; número demora mais para falar."""
    o = '// Gerado a partir da narracao: inicio, fim, texto\nstruct Leg { float a, b; const char* s; };\nstatic const Leg LEG[] = {\n'
    for l in tempos:
        p = l['leg'].split('|'); t = l['t0']; d = l['t1'] - l['t0']
        w = [len(x) + 3 + (4 if any(c.isdigit() for c in x) else 0) + (12 if '1997' in x else 0) for x in p]
        for x, k in zip(p, w):
            e = t + d * k / sum(w); s = x.replace('\\', '\\\\').replace('"', '\\"')
            o += '  {%.2ff, %.2ff, "%s"},\n' % (t, e, s); t = e
    return o + '};\n'

if __name__ == '__main__':
    v = json.load(open(sys.argv[1], encoding='utf8')); saida = sys.argv[2]; os.makedirs(saida, exist_ok=True)
    m = os.environ.get('DML_CARTOON') or os.path.expanduser('~/.cache/dml-cartoon')
    k = Kokoro(f'{m}/kokoro.onnx', f'{m}/voices.bin'); SR = 24000
    out = [np.zeros(int(.15 * SR), np.float32)]; t = .15; tempos = []
    for f in v['falas']:
        a, sr = k.create(f['fala'], voice=v['voz'], speed=v['velocidade'], lang='pt-br'); assert sr == SR
        a = np.asarray(a, np.float32).reshape(-1); on = np.where(abs(a) > .01)[0]; a = a[max(0, on[0] - 600):on[-1] + 1800]
        tempos.append(dict(t0=t, t1=t + len(a) / SR, leg=f['legenda'])); p = f.get('pausa', .3)
        out += [a, np.zeros(int(p * SR), np.float32)]; t += len(a) / SR + p
    sf.write(f'{saida}/narracao.wav', np.concatenate(out), SR)
    json.dump(tempos, open(f'{saida}/tempos.json', 'w', encoding='utf8'), ensure_ascii=False)
    open(f'{saida}/legendas.h', 'w', encoding='utf8').write(legendas(tempos))
    print(f'narração: {t:.2f} s; começo de cada fala:', ' '.join('%.2f' % x['t0'] for x in tempos))
