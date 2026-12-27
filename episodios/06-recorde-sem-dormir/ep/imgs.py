import sys,time;S=__import__('os').environ['ESTUDIO'];sys.path.insert(0,S+'/pmain')
from pathlib import Path
from producao.geradores import imagens as I
p=I.Pintor(Path(S+'/modelos3/realvis')); I.PASSOS=6
# só as imagens usadas no vídeo final, com a semente escolhida
T=[
("livro", "An enormous antique closed book with a blank dark leather cover and golden edges standing on a stone pedestal, wrapped in thick iron chains, single dramatic spotlight from above, dark museum hall, dust in the light, cinematic realistic photograph",[2]),
("corda", "Tiny silhouette of a tightrope walker seen from very far away, crossing between two enormous cliffs above a foggy canyon at sunset, epic wide shot, realistic photograph",[1]),
("fogo", "Huge wall of roaring orange flames and sparks at night filling the frame, black background, realistic photograph",[1]),
("olho", "Extreme macro close-up photograph of a single human eye wide open, brown iris, tired red veins, dark skin shadows, dark room, cold blue light, small bright window reflected on the pupil, sharp detail",[2]),
("quarto", "Cozy american bedroom of the 1960s at night, empty single bed, wooden desk with a lit lamp, large window in the center with dark blue night sky, wooden floor, nobody, cinematic realistic photograph",[2]),
("floresta", "Surreal american bedroom of the 1960s at night where a misty forest path begins inside the room, tall trees growing through the wooden floor, empty single bed, fog, moonlight, nobody, cinematic realistic photograph",[3]),
("cerebro", "Glowing translucent human brain made of thin blue and golden light filaments, side view, floating centered in complete darkness, highly detailed, cinematic",[2]),
("estrada", "Driver point of view through a car windshield of a dark empty two-lane road at night, headlights lighting the asphalt and light fog, trees on both sides, nobody, cinematic realistic photograph",[1]),
("jovemb", "Candid portrait of a clean-shaven college freshman with messy short brown hair and a smooth youthful face, exhausted, pale skin, tired reddish eyes, looking down, plain white t-shirt, dark dorm room at night, cold blue window light, head and shoulders only, realistic photograph, 85mm lens",[2]),
("costasb", "A college student with short brown hair seen from behind, sitting on the edge of a bed in a 1960s bedroom at night, looking at a large window with dark blue sky, warm lamp light, only his back is visible, wide shot, cinematic realistic photograph",[3]),
("altura", "Vertigo view straight down from the edge of an extremely tall skyscraper rooftop to tiny city streets far below, sunset light, nobody, dramatic perspective, realistic photograph",[2]),
("lousa", "Empty old dark green school chalkboard filling the whole frame, faint chalk dust smudges, nothing written, dim side light, realistic photograph",[1]),
("copo", "Close-up of a single glass of whiskey with ice on a wooden bar counter at night, blurred warm lights in the background, no bottles, no text, realistic photograph",[1]),
("noiteb", "Close-up portrait of an exhausted adult woman at night struggling to stay awake, eyes half open looking at the camera, heavy eyelids, face lit by cold blue light, blurred city lights behind her, head and shoulders only, realistic photograph, 85mm lens",[4]),
("carrod", "Side view panning shot of a plain red sports car speeding on an empty desert road at sunset, spinning wheels, heavily motion blurred background, no text, no logo, no numbers, realistic photograph",[1]),
("janela", "Tall dark apartment building at night seen from the street, only one single window lit with warm light, deep blue sky, cinematic realistic photograph",[2]),
("praia", "Empty beach with a wooden pier and gentle waves, old faded black and white photograph, nobody",[1]),
("casa", "Small wooden house with a porch and a big tree in the front yard, old faded black and white photograph, nobody",[1]),
]
for k in range(4):
  for n,q,ss in T:
    if k<len(ss) and not Path(f'ep/{n}{ss[k]}.png').exists():
        t=time.time();p.pintar(q,ss[k]).save(f'ep/{n}{ss[k]}.png');print(n,ss[k],round(time.time()-t),flush=True)
print('FIM',flush=True)
