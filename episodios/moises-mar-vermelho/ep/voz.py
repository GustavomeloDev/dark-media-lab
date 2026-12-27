import sys,os,json,pathlib;S=__import__('os').environ['ESTUDIO'];sys.path.insert(0,S+'/pmain');os.environ['DML_MODELOS']=S+'/modelos3'
from producao.geradores import real as R
R.preparar('narracao',2);F=json.load(open('ep/falas.json'))
for p in sys.argv[1:]:
    i,s=map(int,p.split('_'));b=R.narrar(F[i],s);pathlib.Path(f'ep/f{i}_{s}.wav').write_bytes(b);print('ok',p,flush=True)
