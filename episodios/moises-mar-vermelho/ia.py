import sys,time,json;S=__import__('os').environ['ESTUDIO'];sys.path.insert(0,S+'/pmain')
from pathlib import Path
from producao.geradores import imagens as I
p=I.Pintor(Path(S+'/modelos3/realvis')); I.PASSOS=6
for k,q in enumerate(json.load(open('plano.json'))['cenas']['1']['prompts'],1):
    t=time.time();p.pintar(q,1).save(f'ia{k}.png');print(k,round(time.time()-t),flush=True)
