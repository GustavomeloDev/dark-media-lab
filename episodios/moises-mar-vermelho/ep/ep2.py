"""Cenas 3D do episódio. uso: ep.py cena larg alt amostras saida fps inicio:fim:passo (em quadros) duracao"""
import json, math, os, random, sys, time
import bpy, numpy as np
AQUI = os.getcwd()
nome, larg, alt, am, saida, fps, faixa, DUR = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], float(sys.argv[6]), sys.argv[7], float(sys.argv[8])
base = open('cena.py', encoding='utf-8').read()
# reaproveita materiais, névoa, sombra e gotas da amostra; troca só o laço final
sys.argv = ['cena.py', str(larg), str(alt), str(am), saida, '0:0', 'mo1-g.png', '68', '577', '58', '1290']
exec(compile(base, 'cena.py', 'exec'))
G_ = globals()
for o in [o for o in cena.objects if o.name in ('ceu', 'sombra', 'chao')]: bpy.data.objects.remove(o)
CX = json.load(open('ep/caixas.json'))


def ss(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


class Grade:
    """Malha regular que só troca as posições a cada quadro."""
    def __init__(s, nome, nx, ny, mat, copias=1, **vis):
        u, v = np.meshgrid(np.linspace(0, 1, nx + 1), np.linspace(0, 1, ny + 1)); s.u, s.v = u.ravel(), v.ravel(); n = s.u.size
        i = (np.arange(ny)[:, None] * (nx + 1) + np.arange(nx)).ravel(); f = np.stack([i, i + 1, i + nx + 2, i + nx + 1], 1)
        f = (f[None] + (np.arange(copias) * n)[:, None, None]).reshape(-1, 4); s.f = f
        me = s.me = bpy.data.meshes.new(nome); me.vertices.add(n * copias); me.loops.add(f.size); me.polygons.add(len(f))
        me.loops.foreach_set('vertex_index', f.ravel().astype('i')); me.polygons.foreach_set('loop_start', np.arange(0, f.size, 4, dtype='i'))
        me.update(calc_edges=True); me.polygons.foreach_set('use_smooth', np.ones(len(f), bool)); s.uv = me.uv_layers.new(name='uv')
        me.materials.append(mat); s.o = bpy.data.objects.new(nome, me); cena.collection.objects.link(s.o)
    def por(s, x, y, z, U=None, V=None):
        c = np.stack(np.broadcast_arrays(x, y, z), -1).reshape(-1, 3).astype('f'); s.me.vertices.foreach_set('co', c.ravel())
        if U is not None: s.uv.data.foreach_set('uv', np.stack(np.broadcast_arrays(U, V), -1).reshape(-1, 2)[s.f.ravel()].astype('f').ravel())
        s.me.update()


C_ = json.loads(json.dumps(dict(
    R=dict(ceu=(1.25, .95, .7), luz=.5), A2=dict(ceu=(.62, .74, 1.0), luz=.35), B1=dict(ceu=(1, .92, .85), luz=1), C1=dict(ceu=(.62, .74, 1.0), luz=.35), D=dict(ceu=(.6, .72, 1.0), luz=.45),
    E=dict(ceu=(.8, .86, 1.0), luz=.45), F=dict(ceu=(1, 1, 1), luz=1), G=dict(ceu=(1, 1, 1), luz=1), H=dict(ceu=(1, 1, 1), luz=1.1, img='ep/aurora.png'), I=dict(ceu=(1, 1, 1), luz=1.0, img='ep/aurora.png'))))[nome]
# céu maior, com cor por cena
if C_.get('img'): tc.image = img(C_['img'])
tint = C.no('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); tint.inputs['Factor'].default_value = 1; tint.inputs['B'].default_value = (*C_['ceu'], 1)
C.liga(tc.outputs[0], tint.inputs['A']); C.liga(tint.outputs['Result'], C.b.inputs['Emission Color'])
gc = Grade('ceu', 1, 1, C.m); horiz = .285 if not C_.get('img') else .306
def ceu_em(t, vel=0, lado=0):
    z = 1 + .004 * vel * t
    gc.por((gc.u - .5) * 230 * z + lado, 135., 9 - horiz * 336 * z + gc.v * 336 * z, gc.u, gc.v)
for l in bpy.data.lights: l.energy *= C_['luz']
chao = Grade('chao', 90, 220, B.m)
_y = chao.v * 165 - 28; _x = (chao.u - .5) * 60
chao.por(_x, _y, .07 * np.sin(_x * 1.05) * np.sin(_y * .47) * (ss((np.hypot(_x, _y) - 1.6) / 3) if nome in 'A2 E F I' else .06), _x / 5.5 + .37, _y / 8 + .2)

par = {l: Grade(f'parede{l}', 300, 64, A.m) for l in (-1, 1)} if nome not in ('B1', 'R', 'A2', 'C1', 'D', 'E') else {}
MAR = Grade('mar', 260, 320, A.m) if nome in ('A2', 'C1', 'D', 'E') else None
def mar(t, a_de_y, agito=1.0, desloca=0.0):
    if MAR:  # mar fechado: superfície única, sem emenda no meio nem buracos
        g = MAR; q_ = 2 * g.u - 1; x = np.sign(q_) * (8 * np.abs(q_) + 74 * np.abs(q_) ** 3); y = 3 + 132 * g.v ** 1.8 + .35 * np.sin(.5 * x + .4) * (1 - g.v); praia = ss((y - 2.6) / 5)
        o_ = .10 * np.sin(1.1 * y + .35 * x + 2.2 * t) + .09 * np.sin(1.3 * x - .7 * y + 1.7 * t) + .06 * np.sin(2.1 * x + 1.9 * y - 2.6 * t) + .11 * np.sin(.55 * y - .31 * x + 1.2 * t)
        z = -.05 + praia * (.52 + .75 * agito * o_ * ss((60 - y) / 50))
        w1 = .22 * np.sin(.23 * y + .11 * x) + .16 * np.sin(.41 * x - .13 * y + 2); w2 = .24 * np.sin(.19 * x + .27 * y + 1) + .15 * np.sin(.47 * y - .2 * x)
        g.por(x, y, z, (y * .93 + x * .37) / 9 + w1, 14.128 + (x * .93 - y * .37) / 9 + w2)
    for lado, g in par.items():
        y = -13 + 148 * g.u ** 1.35; praia = np.ones_like(y); a = a_de_y(y)
        topo = .22 * praia + (.3 + 9.2 * praia) * a + .10 * agito * np.sin(1.1 * y + 2.2 * t) * praia + a * .4 * np.sin(.37 * y + 1.3 * t + lado) + a * .12 * np.sin(1.7 * y - 2.4 * t)
        h = np.minimum(g.v / .72, 1); fora = np.maximum(0, (g.v - .72) / .28); w_ = ss(a * 8); z = topo * (h + (1 - h) * (1 - w_)) - .05
        x = 4.1 * a + a * (.9 * (1 - h) ** 2 + .28 * np.sin(.45 * y + 1.1 * t + lado) + .1 * np.sin(1.4 * y - 2 * t + 1.3 * z) + .05 * np.sin(2.3 * z + .8 * y + 2.6 * t) - .5 * h ** 4)
        X = fora ** 1.5 * 82; x = x + X + .02
        z = z + (.09 + .28 * (agito - 1)) * np.sin(1.3 * x + 1.7 * t) * np.sin(.9 * y - 1.2 * t) * (fora > 0) * praia
        g.por(lado * x, y, z, y / 9 + (.37 if lado > 0 else 0) * a, np.where(g.v <= .72, g.v * 1.15 * w_ + 1.128 * (1 - w_), .828 + X / 9 + .3 * (1 - a)))
    ru.inputs['W'].default_value = t * .55; desce.inputs[1].default_value = (0, t * .07, 0); rf.inputs['W'].default_value = t * .9; es_.inputs[2].default_value = (0, t * .18, 0)
    for yy, n, k2 in nevoas:
        n.inputs['W'].default_value = t * .5 + yy; a = float(a_de_y(np.array([yy]))[0]); k2.inputs[1].default_value = {9: 0, 20: .12}.get(yy, .35)


def recorte(arq, forca, tom_=(.72, .76, .86)):
    M_ = Mat('r_' + arq); t_ = M_.no('ShaderNodeTexImage', image=img(arq), extension='CLIP'); mu = M_.no('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); mu.inputs['Factor'].default_value = 1; mu.inputs['B'].default_value = (*tom_, 1)
    M_.liga(t_.outputs[0], mu.inputs['A']); e = M_.no('ShaderNodeEmission'); e.inputs[1].default_value = forca; M_.liga(mu.outputs['Result'], e.inputs[0])
    tr_ = M_.no('ShaderNodeBsdfTransparent'); mx_ = M_.no('ShaderNodeMixShader'); M_.liga(t_.outputs[1], mx_.inputs[0]); M_.liga(tr_.outputs[0], mx_.inputs[1]); M_.liga(e.outputs[0], mx_.inputs[2]); M_.liga(mx_.outputs[0], M_.t.nodes['Material Output'].inputs[0])
    return M_.m, img(arq).size[:]


class Gente:
    """Vários recortes da mesma imagem numa malha só. pos: (x, y, altura, fase)."""
    def __init__(s, arq, pos, forca, tom_=(.72, .76, .86), vento=1.0):
        m_, (W, H) = recorte(arq, forca, tom_); s.pos = np.array(pos, float); n = len(pos); s.g = Grade('g' + arq, 12, 30, m_, n); s.vento = vento
        x0, x1, y0, y1, corpo = CX[arq]; mg = 14; s.h = (y1 - y0); g = s.g
        s.px = x0 - mg + (x1 - x0 + 2 * mg) * g.u; s.py = np.minimum(H, y1 + 6) - (np.minimum(H, y1 + 6) - y0 + mg) * g.v
        s.sg = np.where(np.arange(n) % 2, -1.0, 1.0)[:, None]; s.dx = (s.px - corpo[0]) / corpo[1]; s.z = (y1 - s.py) / corpo[1]; s.U = np.tile(s.px / W, n); s.V = np.tile(1 - s.py / H, n)
        s.sm = Grade('sm' + arq, 1, 1, S.m, n); s.quadro(0)
    def quadro(s, t, dy=0, passo=0):
        P = s.pos; h = P[:, 2:3]; fz = P[:, 3:4]; z = s.z[None] * h; ba = ss((1.25 - z) / 1.25) * ss((z + .02) / .18) * s.vento
        bob = passo * .03 * np.abs(np.sin(3.2 * t + fz)); inc = passo * .018 * np.sin(3.2 * t + fz)
        x = P[:, :1] + s.sg * s.dx[None] * h + ba * (.035 * np.sin(3.1 * t + 3.2 * z + fz) + .018 * np.sin(6.3 * t + 5 * z + fz)) + (inc + .012 * np.sin(1.1 * t + fz)) * z
        y = np.broadcast_to(P[:, 1:2] + dy, x.shape); s.g.por(x, y, z + bob, s.U, s.V)
        q = s.sm; s.sm.por(P[:, :1] + (q.u[None] - .5) * h * 1.05, P[:, 1:2] + dy + (q.v[None] - .6) * h * .95, .012 + .0004 * (fz % 7), np.tile(q.u, len(P)), np.tile(q.v, len(P)))


rn = random.Random(5)
def povo(n, xs, ys, forca, alturas=(1.55, 1.85), vento=1, corredor=False):
    pos = []; tent = 0
    while len(pos) < n and tent < 9000:
        tent += 1; y = ys[0] + (ys[1] - ys[0]) * rn.random(); x = rn.uniform(*xs)
        if any(abs(x - q[0]) < .62 and abs(y - q[1]) < .9 for q in pos): continue
        pos.append((x, y, rn.uniform(*alturas), rn.random() * 6.28))
    pos.sort(key=lambda q: q[1])
    return [Gente(f'ep/povo{k + 1}-r.png', pos[k::4], forca, vento=vento) for k in range(4) if pos[k::4]]


def vento_areia(t, forca):
    vs, fs = [], []
    for k in range(int(1500 * forca)):
        r = random.Random(k); y = -5 + 16 * r.random(); z = .02 + 1.5 * r.random() ** 3; v_ = 7 + 6 * r.random(); x = ((r.random() * 24 + v_ * t) % 24) - 12; c = .10 + .22 * r.random(); e_ = .0035 + .004 * r.random(); i = len(vs)
        vs += [(x - c, y, z - e_), (x + c, y, z - e_), (x + c, y, z + e_), (x - c, y, z + e_)]; fs.append((i, i + 1, i + 2, i + 3))
    for o in [o for o in cena.objects if o.name.startswith('vento')]: bpy.data.objects.remove(o)
    me = bpy.data.meshes.new('vento'); me.from_pydata(vs, [], fs); me.materials.append(PO.m); cena.collection.objects.link(bpy.data.objects.new('vento', me))
PO = Mat('po'); PO.b.inputs['Base Color'].default_value = (.4, .3, .2, 1); PO.b.inputs['Emission Color'].default_value = (.5, .38, .26, 1); PO.b.inputs['Emission Strength'].default_value = .35


def camera(loc, alvo, lente=27, gira=0):
    from mathutils import Vector
    d = Vector(alvo) - Vector(loc); cam.location = loc; gc.o.location.x = .72 * 140 * d.x / d.y; cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler(); cam.data.lens = lente

CAMY = {'G': lambda t: -5.2 + .75 * t, 'H': lambda t: 1.5 - 4.5 * float(ss(t / DUR)), 'I': lambda t: -7.2 + 3.3 * float(ss(t / DUR))}
def chuva(q):
    SEM[:] = [g for g in SEM0 if g[1] > CAMY[nome](t) + 4.5]; gotas(q)
fechado = lambda y: np.zeros_like(np.asarray(y, float))
aberto = lambda y: np.ones_like(np.asarray(y, float))
if nome in ('A2', 'I'): M1 = Gente('mo1-g.png', [(0, 0, 2.0, 0)], .62)
if nome in ('E', 'F'): M1 = Gente('ep/braco-r.png', [(0, 0, 2.0, 0)], .62, vento=1.8 if nome == 'E' else 1.2)
if nome == 'B1': PV = povo(46, (-5.5, 5.5), (0, 26), .5)
if nome == 'C1': PV = povo(44, (-7, 7), (-3.2, 2.2), .42); M1 = Gente('mo1-g.png', [(0, 3.4, 2.0, 0)], .6)
if nome == 'D':
    PV = povo(90, (-9, 9), (-8, 2.0), .42)
    BR, _, kb = veu('raio', (1, .86, .6), .55); pw = BR.no('ShaderNodeMath', operation='POWER'); pw.inputs[1].default_value = 2.2; k_ = kb.inputs[0].links[0].from_socket; BR.liga(k_, pw.inputs[0]); BR.liga(pw.outputs[0], kb.inputs[0]); rb = Grade('raio', 1, 1, BR.m); rb.por((rb.u - .5) * 9, 7., -22 + rb.v * 62, rb.u, rb.v)
if nome == 'G': PV = povo(60, (-2.9, 2.9), (-2, 40), .46)
if nome == 'E':
    for l in bpy.data.lights: pass
def abre_f(t): return lambda y: ss(((t - .5) * 21 - (y - 3)) / 26)
abre = lambda y, t: float(ss(((t - .5) * 21 - (y - 3)) / 26)) if nome == 'F' else (1.0 if nome in 'GHI' else 0.0)


if nome == 'R':
    MD = Mat('madeira'); MD.b.inputs['Base Color'].default_value = (.13, .065, .03, 1); MD.b.inputs['Roughness'].default_value = .55
    nz = MD.no('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 14; bm = MD.no('ShaderNodeBump'); bm.inputs['Strength'].default_value = .4; MD.liga(nz.outputs[0], bm.inputs['Height']); MD.liga(bm.outputs[0], MD.b.inputs['Normal'])
    BZ = Mat('bronze'); BZ.b.inputs['Base Color'].default_value = (.5, .27, .09, 1); BZ.b.inputs['Metallic'].default_value = .9; BZ.b.inputs['Roughness'].default_value = .35
    def peca(op, mat, pai=None, **k):
        op(**k); o = bpy.context.object; o.data.materials.append(mat.m); o.data.polygons.foreach_set('use_smooth', np.ones(len(o.data.polygons), bool)); o.parent = pai; return o
    P_ = bpy.ops.mesh; RODAS = []; CARROS = []
    def carro(x, y):
        bpy.ops.object.empty_add(location=(x, y, 0)); c = bpy.context.object; CARROS.append((c, x))
        for yy in (0, 1.35):
            bpy.ops.object.empty_add(location=(0, yy, .52)); e = bpy.context.object; e.parent = c; RODAS.append(e); q90 = (math.pi / 2, 0, 0)
            peca(P_.primitive_torus_add, MD, e, major_radius=.48, minor_radius=.034, major_segments=64, minor_segments=12, rotation=q90)
            peca(P_.primitive_torus_add, BZ, e, major_radius=.515, minor_radius=.014, major_segments=64, minor_segments=8, rotation=q90)
            peca(P_.primitive_cylinder_add, BZ, e, radius=.075, depth=.2, rotation=q90)
            for k in range(6):
                a = k * math.pi / 3; peca(P_.primitive_cylinder_add, MD, e, radius=.021, depth=.44, location=(.25 * math.sin(a), 0, .25 * math.cos(a)), rotation=(0, a, 0))
        peca(P_.primitive_cylinder_add, MD, c, radius=.035, depth=1.6, location=(0, .67, .52), rotation=(math.pi / 2, 0, 0))
        peca(P_.primitive_cube_add, MD, c, size=1, location=(.12, .67, .62)).scale = (.95, 1.0, .05)
        for z_, r_ in ((.95, .018), (1.32, .026)):  # corrimão curvo da frente
            for k in range(14):
                a = -math.pi / 2 + (k + .5) * math.pi / 14; o_ = peca(P_.primitive_cylinder_add, BZ if z_ > 1 else MD, c, radius=r_, depth=.125, location=(.1 + .52 * math.cos(a), .67 + .5 * math.sin(a), z_), rotation=(math.pi / 2, 0, a))
        for k in range(7):
            a = -math.pi / 2 + k * math.pi / 6; peca(P_.primitive_cylinder_add, MD, c, radius=.017, depth=.7, location=(.1 + .52 * math.cos(a), .67 + .5 * math.sin(a), .97))
        CO = Mat('couro'); CO.b.inputs['Base Color'].default_value = (.16, .05, .025, 1); CO.b.inputs['Roughness'].default_value = .7
        g = Grade('couro', 24, 6, CO.m); A_ = -math.pi / 2 + g.u * math.pi; g.por(.1 + .5 * np.cos(A_), .67 + .48 * np.sin(A_), .64 + .5 * g.v + .04 * np.sin(g.u * 9), g.u, g.v); g.o.parent = c
        peca(P_.primitive_cylinder_add, MD, c, radius=.035, depth=2.6, location=(1.75, .67, .72), rotation=(0, math.pi / 2 - .1, 0))
        return c
    carro(-.05, 0); carro(-1.7, 3.4); GU = [Gente('ep/povo4-r.png', [(-.12, .75, 1.75, 1), (-1.8, 4.15, 1.75, 2)], .10)]
    for g_ in GU: g_.g.o.location.z = .64; bpy.data.objects.remove(g_.sm.o)
    bpy.ops.object.light_add(type='AREA', location=(2.5, 7, 3.2)); l = bpy.context.object; l.data.energy = 900; l.data.size = 3; l.data.color = (1, .6, .28)
    from mathutils import Vector as V3; l.rotation_euler = (V3((0, 0, .6)) - V3(l.location)).to_track_quat('-Z', 'Y').to_euler()
_r = random.Random(9); SEM[:] = [(_r.choice((-1, 1)), -7 + 60 * _r.random() ** 1.3, *q[2:]) for q in SEM]; suave = lambda x: 1.0; SEM0 = SEM[:]
a0, a1, ap = map(int, faixa.split(':'))
for qd in range(a0, a1, ap):
    arq = f"{AQUI}/{saida}-{qd:04d}.png"
    if os.path.exists(arq): continue
    t = qd / fps; s = float(ss(t / DUR)); p = t / DUR; ini_ = time.time()
    for o in [o for o in cena.objects if o.name.startswith('gotas')]: bpy.data.objects.remove(o)
    if nome == 'A2': ceu_em(t, 3); mar(t + 3, fechado, 1.35); M1.quadro(t); camera((.5 - .5 * s, -5.6 + 1.9 * s, 1.15 + .25 * s), (.0, 4, 1.7), 33)
    if nome == 'B1':
        ceu_em(t, 1); [g.quadro(t, dy=.95 * t, passo=1) for g in PV]; camera((-1.6 + 2.6 * s, -3.4 + 1.3 * t, 1.5 + .5 * s), (.2, 14, 1.9))
    if nome == 'C1': ceu_em(t, 2); mar(t + 9, fechado, 1.4); [g.quadro(t, dy=-.12 * t, passo=.35) for g in PV]; M1.quadro(t); camera((1.6 - 1.2 * s, -7.6 + .9 * s, 2.35), (0, 6, 1.7))
    if nome == 'D': ceu_em(t, 2); mar(t + 14, fechado, 1.5); [g.quadro(t) for g in PV]; kb.inputs[1].default_value = 2.2 * float(ss((t - .4) / 2)); camera((-1.5 + 1.5 * s, -17 + 5.5 * s, 9.5 - 5.6 * s), (0, 8 - 1 * s, 2.0))
    if nome == 'E': ceu_em(t, 9); mar(t + 20, fechado, 1.6 + .9 * s); M1.quadro(t * 1.5); camera((-1.7 + 2.5 * s, -4.9 + .7 * s, .7 + .4 * s), (.05, 2, 1.62), 38)
    if nome == 'F':
        ceu_em(t, 3); mar(t, abre_f(t)); M1.quadro(t); gotas(t); k = float(ss(t / 7)); camera((.55 * math.sin(k * 2.2), -6.2 + 2.6 * k, 1.0 + .75 * k), (.2 * k, 12, 2.7 + .6 * k))
    if nome == 'G': ceu_em(t, 2); mar(t + 8, aberto); chuva(t + 8); [g.quadro(t, dy=1.0 * t, passo=1) for g in PV]; camera((-2.0 + 3.4 * s, -5.2 + .75 * t, 1.25 + 1.0 * s), (.3, 14, 3.1))
    if nome == 'H': ceu_em(t, 1); mar(t + 14, aberto); chuva(t + 14); camera((.0 + .5 * math.sin(p * 2), 1.5 - 4.5 * s, .7 + 4.4 * s), (0, 22, 3.2 + .3 * s))
    if nome == 'I': ceu_em(t, 1); mar(t + 21, aberto); chuva(t + 21); M1.quadro(t); camera((-.4 + .4 * s, -7.2 + 3.3 * s, 2.9 - 1.6 * s), (0, 10, 2.9 - .2 * s))
    if nome == 'R':
        ceu_em(t, 1); chao.por(_x, _y, .015 * np.sin((_x + 4 * t) * 5) * np.sin(_y * 3), (_x + 4.2 * t) / 5.5 + .37, _y / 8)
        for e in RODAS: e.rotation_euler = (0, 8.1 * t, 0)
        for k, (c, x_) in enumerate(CARROS): c.location.z = -.035 + .02 * abs(math.sin(15 * t + k)); c.rotation_euler = (0, .012 * math.sin(17 * t + k), 0); c.location.x = x_ + .12 * t
        [g.quadro(t * 2) for g in GU]; camera((-.75 + .5 * s, -2.35 + .1 * s, .42), (.05, .9, .98), 27)
    r.filepath = arq; _ = 0; bpy.ops.render.render(write_still=True); print('QUADRO', nome, qd, round(time.time() - ini_, 1), flush=True)
