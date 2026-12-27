import sys;S=__import__('os').environ['ESTUDIO'];sys.path.insert(0,S+'/pmain')
import os;os.environ['DML_MODELOS']=S+'/modelos3'
from producao.geradores import real as R
R.preparar('narracao')
for i,t in list(enumerate(["As águas se partiram.","O chão secou.","E o mar virou um muro, à direita e à esquerda."]))[:1]:
    for s in (1,):
        open(f'v{i}_{s}.wav','wb').write(R.narrar(t,s));print(i,s,flush=True)
