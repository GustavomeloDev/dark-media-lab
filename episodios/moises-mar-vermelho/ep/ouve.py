import json,glob,sys,wave,numpy as np,subprocess
from faster_whisper import WhisperModel
F=json.load(open('ep/falas.json'));m=WhisperModel('../modelos3/whisper',device='cpu',compute_type='int8',cpu_threads=4)
for i in map(int,sys.argv[1:]):
    for f in sorted(glob.glob(f'ep/f{i}_*.wav')):
        A=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f,'-ac','1','-ar','16000','-f','f32le','-'],capture_output=True).stdout,'float32')
        s,_=m.transcribe(A,language='pt',beam_size=2);print(f[4:],'|',''.join(x.text for x in s).strip(),'|' ,F[i][:60],flush=True)
