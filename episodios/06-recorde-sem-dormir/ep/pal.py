import wave,json,numpy as np
from faster_whisper import WhisperModel
w=wave.open('ep/voz.wav');a=np.frombuffer(w.readframes(w.getnframes()),'<i2').astype('float32')/32768
import glob;m=WhisperModel('../modelos3/whisper',device='cpu',compute_type='int8',cpu_threads=3)
s,_=m.transcribe(a,language='pt',word_timestamps=True,beam_size=3);P=[(x.word.strip(),round(float(x.start),2),round(float(x.end),2)) for g in s for x in g.words]
json.dump(P,open('ep/pal.json','w'),ensure_ascii=False);print(' '.join(f'{a}@{b}-{c}' for a,b,c in P))
