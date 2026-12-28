"""Transcreve fala por fala e mostra ao lado do texto escrito. Não substitui ouvir.  Uso: ouvir.py video.json tempos.json audio.wav"""
import json, os, sys
import sherpa_onnx as s, soundfile as sf
m = (os.environ.get('DML_CARTOON') or os.path.expanduser('~/.cache/dml-cartoon')) + '/whisper/base-'
r = s.OfflineRecognizer.from_whisper(encoder=m + 'encoder.int8.onnx', decoder=m + 'decoder.int8.onnx', tokens=m + 'tokens.txt', language='pt', num_threads=4)
v = json.load(open(sys.argv[1], encoding='utf8')); T = json.load(open(sys.argv[2], encoding='utf8')); a, sr = sf.read(sys.argv[3], dtype='float32')
a = a if a.ndim == 1 else a.mean(1)
for f, t in zip(v['falas'], T):
    x = r.create_stream(); x.accept_waveform(sr, a[int(t['t0'] * sr):int((t['t1'] + .1) * sr)]); r.decode_stream(x)
    print(f"{t['t0']:6.2f}  escrito: {f['fala']}\n        ouvido:  {x.result.text.strip()}")
