"""Gera o filme ou uma folha de quadros do estilo gráfico.  Uso: rodar.py filme.py saida.mp4 duracao | rodar.py filme.py folha.png quadros 0.4 5 9"""
import importlib.util, os, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor

def carrega(caminho):
    s = importlib.util.spec_from_file_location('filme', caminho); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

def trecho(a):
    caminho, ini, fim, arq = a; m = carrega(caminho)
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{motor.W}x{motor.H}', '-r', str(motor.FPS), '-i', '-',
        '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17', '-threads', '1',
        '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', arq], stdin=subprocess.PIPE)
    for i in range(ini, fim): p.stdin.write(m.quadro(i / motor.FPS).convert('RGB').tobytes())
    p.stdin.close()
    if p.wait(): raise RuntimeError('o ffmpeg falhou')
    return arq

if __name__ == '__main__':
    filme, saida = sys.argv[1:3]
    if sys.argv[3] == 'quadros':
        ts = [float(x) for x in sys.argv[4:]]; w, h = 360, 640; c = min(len(ts), 6)
        m = carrega(filme); o = motor.Image.new('RGB', (c * w, -(-len(ts) // c) * h))
        for i, t in enumerate(ts): o.paste(m.quadro(t).convert('RGB').resize((w, h), motor.Image.LANCZOS), (i % c * w, i // c * h))
        o.save(saida); print(saida); sys.exit()
    n = round(float(sys.argv[3]) * motor.FPS); k = max(4, n // 250); c = [n * i // k for i in range(k + 1)]
    with ProcessPoolExecutor(4) as ex: partes = list(ex.map(trecho, [(filme, c[i], c[i + 1], f'{saida}.{i:03d}.mp4') for i in range(k)]))
    lista = saida + '.txt'; open(lista, 'w').write(''.join(f"file '{os.path.abspath(x)}'\n" for x in partes))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lista, '-c', 'copy', saida], check=True)
    for x in partes + [lista]: os.remove(x)
    print('done', saida)
