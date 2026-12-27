import sys,time;S=__import__('os').environ['ESTUDIO'];sys.path.insert(0,S+'/pmain')
from pathlib import Path
from producao.geradores import imagens as I
p=I.Pintor(Path(S+'/modelos3/realvis')); I.PASSOS=6
F="plain light gray studio background, soft light, realistic photograph"
B="Full body photograph from behind of an elderly man with long white hair, wearing a dark red hooded cloak down to the ground, one arm raised high holding up a tall wooden staff, very long wide sleeve, "+F
R="Close-up portrait of an elderly hebrew prophet with olive skin and long white beard, dark red hood over his head, calm determined eyes, head and shoulders only, dark stormy sky blurred behind, warm golden rim light, realistic photograph, 85mm lens"
C="Dark silhouettes of ancient Egyptian war chariots pulled by horses charging across the desert at dusk, huge dust clouds, backlit deep orange sky, wide shot, realistic photograph"
P="Full body photograph from behind of {}, walking away, robe down to the ground, "+F
T=[("carros1",C,1),("braco1",B,1),("braco2",B,2),("rosto1",R,1),("rosto2",R,2),("carros2",C,2),
("povo1",P.format("an ancient hebrew woman wearing a long beige robe and a large brown head scarf"),1),("povo2",P.format("an ancient hebrew man wearing an ochre robe and a cloth head covering, big sack on his back"),1),
("povo3",P.format("an ancient hebrew woman wearing a faded blue robe and a cream head scarf"),2),("povo4",P.format("an ancient hebrew old man wearing a dark brown hooded cloak"),3),
("aurora","Calm golden sunrise sky with soft glowing clouds, sun just below the horizon in the center, sky only, realistic photograph",1),("braco3",B,3),("braco4",B,4),("rosto3",R,3)]
for n,q,s in T:
    if Path(f'ep/{n}.png').exists(): continue
    t=time.time();p.pintar(q,s).save(f'ep/{n}.png');print(n,round(time.time()-t),flush=True)
