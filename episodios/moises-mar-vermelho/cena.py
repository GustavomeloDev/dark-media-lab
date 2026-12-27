"""Amostra: Moisés recortado de uma imagem realista, dentro de um mar em 3D que se abre. Só processador.
uso: cena.py largura altura amostras prefixo quadros(a,b,c ou i:f) personagem.png x0 x1 y0 y1"""
import math
import os
import sys
import time

import bpy

AQUI = os.getcwd()
larg, alt, amostras, saida = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
q = sys.argv[5]
quadros = range(*map(int, q.split(":"))) if ":" in q else [int(x) for x in q.split(",")]
pers, cx0, cx1, cy0, cy1 = sys.argv[6], *map(int, sys.argv[7:11])
FPS = 24
bpy.ops.wm.read_factory_settings(use_empty=True)
cena = bpy.context.scene


def img(nome):
    return bpy.data.images.load(f"{AQUI}/{nome}")


def suave(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


class Mat:
    def __init__(self, nome):
        self.m = bpy.data.materials.new(nome); self.m.use_nodes = True
        self.t = self.m.node_tree; self.b = self.t.nodes["Principled BSDF"]
    def no(self, tipo, **kw):
        n = self.t.nodes.new(tipo)
        for k, v in kw.items(): setattr(n, k, v)
        return n
    def liga(self, a, b): self.t.links.new(a, b)


def malha(nome, nx, ny, f, uv, mat):
    pts = [(i / nx, j / ny) for j in range(ny + 1) for i in range(nx + 1)]
    fs = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(ny) for i in range(nx)]
    me = bpy.data.meshes.new(nome); me.from_pydata([f(*p) for p in pts], [], fs)
    me.polygons.foreach_set("use_smooth", [True] * len(fs))
    cam_uv = me.uv_layers.new(name="uv"); uvs = [uv(*p) for p in pts]
    cam_uv.data.foreach_set("uv", [c for l in me.loops for c in uvs[l.vertex_index]])
    o = bpy.data.objects.new(nome, me); me.materials.append(mat); cena.collection.objects.link(o)
    return o


# água: a foto da parede de água sobre a malha, com a coordenada torcida por ruído que anda no tempo
A = Mat("agua")
uvn = A.no("ShaderNodeUVMap")
ru = A.no("ShaderNodeTexNoise", noise_dimensions="4D"); ru.inputs["Scale"].default_value = 3.0; ru.inputs["Detail"].default_value = 3
A.liga(uvn.outputs[0], ru.inputs["Vector"])
su = A.no("ShaderNodeVectorMath", operation="MULTIPLY_ADD"); su.inputs[1].default_value = (0.10, 0.16, 0)
A.liga(ru.outputs["Color"], su.inputs[0]); A.liga(uvn.outputs[0], su.inputs[2])
desce = A.no("ShaderNodeVectorMath", operation="ADD"); A.liga(su.outputs[0], desce.inputs[0])
ta = A.no("ShaderNodeTexImage", image=img("agua.png"), extension="MIRROR"); A.liga(desce.outputs[0], ta.inputs[0])
sx = A.no("ShaderNodeSeparateXYZ"); A.liga(uvn.outputs[0], sx.inputs[0])
rf = A.no("ShaderNodeTexNoise", noise_dimensions="4D"); rf.inputs["Scale"].default_value = 9; rf.inputs["Detail"].default_value = 8; rf.inputs["Roughness"].default_value = 0.7
es_ = A.no("ShaderNodeVectorMath", operation="MULTIPLY_ADD"); es_.inputs[1].default_value = (2.2, 0.8, 1); A.liga(uvn.outputs[0], es_.inputs[0]); A.liga(es_.outputs[0], rf.inputs["Vector"])
crista = A.no("ShaderNodeFloatCurve"); cv = crista.mapping.curves[0]
for p_, val in ((0.0, .62), (.07, .34), (.2, .12), (.55, .10), (.74, .42), (.83, .72), (.88, .5), (.95, .2)): cv.points.new(p_, val)
cv.points[-1].location = (1, .1); cv.points[0].location = (0, .62); crista.mapping.update(); A.liga(sx.outputs[1], crista.inputs[1])
sf = A.no("ShaderNodeMath", operation="ADD"); A.liga(crista.outputs[0], sf.inputs[0]); A.liga(rf.outputs[0], sf.inputs[1])
lf = A.no("ShaderNodeMapRange"); lf.inputs["From Min"].default_value = .84; lf.inputs["From Max"].default_value = 1.3; lf.inputs["To Max"].default_value = .92; A.liga(sf.outputs[0], lf.inputs[0])
cf = A.no("ShaderNodeMix", data_type="RGBA"); cf.inputs["B"].default_value = (.72, .82, .84, 1); A.liga(lf.outputs[0], cf.inputs["Factor"]); A.liga(ta.outputs[0], cf.inputs["A"])
A.liga(cf.outputs["Result"], A.b.inputs["Base Color"]); A.liga(cf.outputs["Result"], A.b.inputs["Emission Color"])
rr = A.no("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = .3; rr.inputs["To Max"].default_value = .95; A.liga(lf.outputs[0], rr.inputs[0]); A.liga(rr.outputs[0], A.b.inputs["Roughness"])
A.b.inputs["Emission Strength"].default_value = 0.35
bp = A.no("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.5; bp.inputs["Distance"].default_value = 0.25
A.liga(ta.outputs[0], bp.inputs["Height"]); A.liga(bp.outputs[0], A.b.inputs["Normal"])

# areia
B = Mat("areia")
uvb = B.no("ShaderNodeUVMap"); tb = B.no("ShaderNodeTexImage", image=img("areia.png"), extension="MIRROR"); B.liga(uvb.outputs[0], tb.inputs[0])
es = B.no("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); es.inputs["Factor"].default_value = 1; es.inputs["B"].default_value = (.62, .56, .5, 1)
B.liga(tb.outputs[0], es.inputs["A"]); B.liga(es.outputs["Result"], B.b.inputs["Base Color"])
B.b.inputs["Roughness"].default_value = 0.62
bb = B.no("ShaderNodeBump"); bb.inputs["Strength"].default_value = 0.3; bb.inputs["Distance"].default_value = 0.05
B.liga(tb.outputs[0], bb.inputs["Height"]); B.liga(bb.outputs[0], B.b.inputs["Normal"])
malha("chao", 60, 160, lambda u, v: ((u - .5) * 40, v * 150 - 14, 0.07 * math.sin(u * 40) * math.sin(v * 70) * suave((math.hypot((u - .5) * 40, v * 150 - 14) - 1.6) / 3)), lambda u, v: (u * 40 / 7, v * 150 / 10), B.m)

# céu
C = Mat("ceu")
C.b.inputs["Base Color"].default_value = (0, 0, 0, 1); C.b.inputs["Roughness"].default_value = 1
tc = C.no("ShaderNodeTexImage", image=img("ceu.png")); C.liga(tc.outputs[0], C.b.inputs["Emission Color"]); C.b.inputs["Emission Strength"].default_value = 1.0
ceu = malha("ceu", 1, 1, lambda u, v: ((u - .5) * 170, 135, v * 248 - 60), lambda u, v: (u, v), C.m)
mundo = bpy.data.worlds.new("m"); cena.world = mundo; mundo.use_nodes = True
mundo.node_tree.nodes["Background"].inputs[0].default_value = (0.16, 0.22, 0.3, 1); mundo.node_tree.nodes["Background"].inputs[1].default_value = 0.55

# Moisés: recorte num plano dividido em quadradinhos, para o vento mexer a barra do manto
im = img(pers); W, H = im.size
altura = 2.0; esc = altura / (cy1 - cy0); m = 14
x0, x1, y0, y1 = cx0 - m, cx1 + m, cy0 - m, min(H, cy1 + 4)
D = Mat("moises")
td = D.no("ShaderNodeTexImage", image=im, extension="CLIP")
tom = D.no("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); tom.inputs["Factor"].default_value = 1; tom.inputs["B"].default_value = (.72, .76, .86, 1)
D.liga(td.outputs[0], tom.inputs["A"])
em = D.no("ShaderNodeEmission"); em.inputs[1].default_value = 0.62; D.liga(tom.outputs["Result"], em.inputs[0])
tr = D.no("ShaderNodeBsdfTransparent"); mx = D.no("ShaderNodeMixShader")
D.liga(td.outputs[1], mx.inputs[0]); D.liga(tr.outputs[0], mx.inputs[1]); D.liga(em.outputs[0], mx.inputs[2])
D.liga(mx.outputs[0], D.t.nodes["Material Output"].inputs[0])


def moises(t):
    cx = (cx0 + cx1) / 2
    def f(u, v):
        px, py = x0 + (x1 - x0) * u, y1 - (y1 - y0) * v
        z = (cy1 - py) * esc
        baixo = suave((1.25 - z) / 1.25) * suave((z + 0.02) / 0.18)
        x = (px - cx) * esc + baixo * (0.035 * math.sin(3.1 * t + 3.2 * z) + 0.018 * math.sin(6.3 * t + 5 * z + 4 * u))
        return (x + 0.012 * math.sin(1.1 * t) * z, 0, z)
    return malha("moises", 24, 60, f, lambda u, v: ((x0 + (x1 - x0) * u) / W, 1 - (y1 - (y1 - y0) * v) / H), D.m)


# sombra de contato e névoa: planos com transparência por ruído
def veu(nome, cor, forca):
    V = Mat(nome); e = V.no("ShaderNodeEmission"); e.inputs[0].default_value = (*cor, 1); e.inputs[1].default_value = 1
    t_ = V.no("ShaderNodeBsdfTransparent"); mix = V.no("ShaderNodeMixShader")
    uv_ = V.no("ShaderNodeUVMap"); gr = V.no("ShaderNodeTexGradient", gradient_type="SPHERICAL")
    ce = V.no("ShaderNodeVectorMath", operation="MULTIPLY_ADD"); ce.inputs[1].default_value = (2, 2, 0); ce.inputs[2].default_value = (-1, -1, 0)
    V.liga(uv_.outputs[0], ce.inputs[0]); V.liga(ce.outputs[0], gr.inputs[0])
    n = V.no("ShaderNodeTexNoise", noise_dimensions="4D"); n.inputs["Scale"].default_value = 3; n.inputs["Detail"].default_value = 5; V.liga(uv_.outputs[0], n.inputs["Vector"])
    k = V.no("ShaderNodeMath", operation="MULTIPLY"); V.liga(gr.outputs[1], k.inputs[0])
    k2 = V.no("ShaderNodeMath", operation="MULTIPLY"); V.liga(k.outputs[0], k2.inputs[0]); k2.inputs[1].default_value = forca
    if nome == "sombra": k.inputs[1].default_value = 1.0
    else: V.liga(n.outputs[0], k.inputs[1])
    V.liga(k2.outputs[0], mix.inputs[0]); V.liga(t_.outputs[0], mix.inputs[1]); V.liga(e.outputs[0], mix.inputs[2]); V.liga(mix.outputs[0], V.t.nodes["Material Output"].inputs[0])
    return V, n, k2


S, _, _ = veu("sombra", (0.03, 0.022, 0.018), 0.85)
malha("sombra", 1, 1, lambda u, v: ((u - .5) * 2.1, (v - .6) * 1.9, 0.008), lambda u, v: (u, v), S.m)
nevoas = []
for y, lx, lz, z0 in ((9, 14, 5, -1.6), (20, 20, 9, -2.5), (38, 26, 14, -4), (70, 40, 26, -8)):
    V, n, k2 = veu(f"nevoa{y}", (0.62, 0.7, 0.74), 0)
    malha(f"nevoa{y}", 1, 1, lambda u, v, y=y, lx=lx, lz=lz, z0=z0: ((u - .5) * lx, y, z0 + v * lz), lambda u, v: (u, v), V.m)
    nevoas.append((y, n, k2))

for loc, rot, en, tam, c in (((0, 40, 14), (-60, 0, 0), 5200, 14, (1, .74, .46)), ((0, -6, 9), (35, 0, 0), 260, 6, (.6, .75, 1))):
    bpy.ops.object.light_add(type="AREA", location=loc, rotation=[math.radians(a) for a in rot])
    l = bpy.context.object.data; l.energy = en; l.size = tam; l.color = c

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); cena.collection.objects.link(cam); cena.camera = cam
cam.data.sensor_fit = "HORIZONTAL"; cam.data.sensor_width = 24; cam.data.lens = 27

r = cena.render
r.engine = "CYCLES"; cena.cycles.device = "CPU"; cena.cycles.samples = amostras; cena.cycles.use_denoising = True; cena.cycles.use_adaptive_sampling = True; cena.cycles.denoising_quality = "FAST"; cena.cycles.denoising_prefilter = "FAST"
cena.cycles.max_bounces = 2; cena.cycles.diffuse_bounces = 1; cena.cycles.glossy_bounces = 1; cena.cycles.transparent_max_bounces = 8
r.resolution_x, r.resolution_y = larg, alt; r.image_settings.file_format = "PNG"; r.use_persistent_data = False
cena.view_settings.view_transform = "Standard"

INICIO, VEL = 0.5, 21.0  # quando começa a abrir e a velocidade da frente, em metros por segundo


def abre(y, t):
    return suave(((t - INICIO) * VEL - (y - 3)) / 26)


import random
G = Mat("gotas"); G.b.inputs["Base Color"].default_value = (.85, .92, .95, 1); G.b.inputs["Emission Color"].default_value = (.75, .85, .9, 1); G.b.inputs["Emission Strength"].default_value = .55
rnd = random.Random(7)
SEM = [(rnd.choice((-1, 1)), 3.5 + 50 * rnd.random() ** 1.5, rnd.random(), .8 + .9 * rnd.random(), rnd.random(), rnd.random(), .007 + .019 * rnd.random() ** 2) for _ in range(9000)]


def gotas(t):
    vs, fs = [], []
    for lado, y, fase, vida, r1, r2, tam in SEM:
        k = ((t / vida) + fase) % 1; idade = k * vida
        a = abre(y, t - idade); praia = suave((y - 2.6) / 6)
        if a < .05: continue
        z = (0.3 + 9.4 * praia) * a * (1 if r2 > .35 else r2 * 2.6) + (1.2 + 2.2 * r1) * idade * (.4 + a * (1 - a) * 4) - 4.9 * idade ** 2
        x = lado * (4.1 * a - .35 - (0.3 + 1.5 * r2) * idade)
        if z < .05: continue
        s = tam * (1 - .5 * k) * (1 + y / 22); i = len(vs)
        vs += [(x - s, y, z), (x, y, z - s * 1.6), (x + s, y, z), (x, y, z + s * 1.6)]; fs.append((i, i + 1, i + 2, i + 3))
    if not vs: return
    me = bpy.data.meshes.new("gotas"); me.from_pydata(vs, [], fs); o = bpy.data.objects.new("gotas", me); me.materials.append(G.m); cena.collection.objects.link(o)


for qd in quadros:
    t = qd / FPS
    for o in [o for o in cena.objects if o.name.startswith(("parede", "moises", "gotas"))]:
        me = o.data; bpy.data.objects.remove(o); bpy.data.meshes.remove(me)
    for lado in (-1, 1):
        def f(u, v, lado=lado):
            y = 3 + 132 * u ** 1.6
            praia = suave((y - 2.6) / 6)
            a = abre(y, t)
            topo = 0.22 * praia + (0.3 + 9.2 * praia) * a + 0.10 * math.sin(1.1 * y + 2.2 * t) * praia
            topo += a * 0.40 * math.sin(0.37 * y + 1.3 * t + lado) + a * .12 * math.sin(1.7 * y - 2.4 * t)
            h = min(v / 0.72, 1); fora = max(0, (v - .72) / .28)
            z = topo * h - 0.05
            x = 4.1 * a + a * (0.9 * (1 - h) ** 2 + 0.28 * math.sin(.45 * y + 1.1 * t + lado) + 0.10 * math.sin(1.4 * y - 2 * t + 1.3 * z) + 0.05 * math.sin(2.3 * z + .8 * y + 2.6 * t) - 0.5 * h ** 4)
            x += fora ** 1.5 * 55 + 0.02
            z += 0.09 * math.sin(1.3 * x + 1.7 * t) * math.sin(.9 * y - 1.2 * t) * (fora > 0) * praia
            return (lado * x, y, z)
        def uv(u, v, lado=lado):
            y = 3 + 132 * u ** 1.6
            return (y / 9 + (0.37 if lado > 0 else 0), v * 1.15 if v <= .72 else .828 + ((v - .72) / .28) ** 1.5 * 55 / 9)
        malha(f"parede{lado}", 260, 56, f, uv, A.m)
    ru.inputs["W"].default_value = t * 0.55
    desce.inputs[1].default_value = (0, t * 0.07, 0)
    moises(t); gotas(t); rf.inputs["W"].default_value = t * .9; es_.inputs[2].default_value = (0, t * .18, 0)
    for y, n, k2 in nevoas:
        n.inputs["W"].default_value = t * 0.5 + y
        a = abre(y, t); k2.inputs[1].default_value = 1.5 * (4 * a * (1 - a)) + 0.35 * a
    s = suave(t / 7)
    cam.location = (0.55 * math.sin(s * 2.2), -6.2 + 2.9 * s, 1.0 + 0.75 * s)
    cam.rotation_euler = (math.radians(95.5 + 1.0 * s), 0, math.radians(0.55 * math.sin(s * 2.2) * 5.5))
    r.filepath = f"{AQUI}/{saida}-{qd:03d}.png"
    i = time.time(); bpy.ops.render.render(write_still=True); print("QUADRO", qd, round(time.time() - i, 1), "s", flush=True)
