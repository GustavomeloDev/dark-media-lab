import sys,time;S=__import__('os').environ['ESTUDIO'];sys.path.insert(0,S+'/pmain')
from pathlib import Path
from producao.geradores import imagens as I
p=I.Pintor(Path(S+'/modelos3/realvis')); I.PASSOS=6
F="plain light gray studio background, soft light, realistic photograph"
B="Full body photograph from behind of an elderly man with long white hair, wearing a dark red hooded cloak down to the ground, one arm raised high holding up a tall wooden staff, very long wide sleeve, "+F
R="Close-up portrait of an elderly hebrew prophet with olive skin and long white beard, dark red hood over his head, calm determined eyes, head and shoulders only, dark stormy sky blurred behind, warm golden rim light, realistic photograph, 85mm lens"
C="Dark silhouettes of ancient Egyptian war chariots pulled by horses charging across the desert at dusk, huge dust clouds, backlit deep orange sky, wide shot, realistic photograph"
P="Full body photograph from behind of {}, walking away, robe down to the ground, "+F
T=[("roda1","Side view close-up of one large wooden spoked wheel of an ancient Egyptian war chariot on desert sand, wheel seen exactly from the side filling the lower half of the frame, dust, backlit orange dusk, realistic photograph",1),
("biga1","Rear view of one ancient Egyptian two-wheeled war chariot with spoked wheels racing away across the desert, warrior standing on it, dust cloud, backlit orange dusk, realistic photograph",1),
]
for n,q,s in T:
    if Path(f'ep/{n}.png').exists(): continue
    t=time.time();p.pintar(q,s).save(f'ep/{n}.png');print(n,round(time.time()-t),flush=True)
