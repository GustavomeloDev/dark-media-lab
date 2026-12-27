import sys,time;S=__import__('os').environ['ESTUDIO'];sys.path.insert(0,S+'/pmain')
from pathlib import Path
from producao.geradores import imagens as I
p=I.Pintor(Path(S+'/modelos3/realvis')); I.PASSOS=6
M="Full body photograph from behind of an elderly prophet with long white hair, wearing a dark red hooded cloak over a brown robe down to the ground, long wide sleeves, standing still, {} plain light gray studio background, soft light, realistic photograph"
P=[("mo1",M.format("tall wooden shepherd staff standing beside him,"),1),("agua","Giant vertical wall of turquoise sea water, face of a huge wave seen straight on filling the whole frame, streaks of white foam, translucent deep teal water, dramatic light, realistic photograph",1),
("ceu","Dramatic dark storm clouds at dawn with golden light breaking through in the center near the horizon, sky only, realistic photograph",1),("mo2",M.format("hood up,"),2),("areia","Wet sand seabed texture seen from directly above, ripples, small puddles and scattered pebbles, even light, realistic photograph",1),("mo3",M.format("tall wooden shepherd staff standing beside him,"),3)]
for n,q,s in P:
    t=time.time();p.pintar(q,s).save(f'{n}.png');print(n,round(time.time()-t),flush=True)
