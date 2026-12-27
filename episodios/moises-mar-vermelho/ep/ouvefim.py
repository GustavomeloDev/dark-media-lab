import re
src=open('ep/ouve.py',encoding='utf-8').read()
i=src.index('for ');exec(src[:i])
mm=[v for v in list(globals().values()) if type(v).__name__=='WhisperModel'][0]
import wave,numpy as np;w=wave.open('ep/fim.wav');A=np.frombuffer(w.readframes(-1),'<i2').astype('f')/32768
for s in mm.transcribe(A,language='pt',beam_size=1)[0]: print(round(s.start,1),round(s.end,1),s.text)
