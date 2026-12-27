"""Teste de viabilidade: corredor do mar em 3D de verdade (Blender/Cycles, só processador)."""
import math, sys, time
import bpy

larg, alt, amostras, saida = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
quadros = [int(x) for x in sys.argv[5].split(",")]
bpy.ops.wm.read_factory_settings(use_empty=True)
cena = bpy.context.scene


def material(nome, cor, rug, trans=0.0, emis=None, forca=0.0):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*cor, 1)
    b.inputs["Roughness"].default_value = rug
    b.inputs["Transmission Weight"].default_value = trans
    if emis:
        b.inputs["Emission Color"].default_value = (*emis, 1)
        b.inputs["Emission Strength"].default_value = forca
    return m, b


def grade(nome, nx, ny, f, mat):
    vs = [f(i / nx, j / ny) for j in range(ny + 1) for i in range(nx + 1)]
    fs = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i)
          for j in range(ny) for i in range(nx)]
    me = bpy.data.meshes.new(nome)
    me.from_pydata(vs, [], fs)
    me.polygons.foreach_set("use_smooth", [True] * len(fs))
    o = bpy.data.objects.new(nome, me)
    o.data.materials.append(mat)
    cena.collection.objects.link(o)
    return o


agua, ba = material("agua", (0.01, 0.16, 0.22), 0.08, 0.0, (0.0, 0.25, 0.3), 0.12)
nt = agua.node_tree
ruido = nt.nodes.new("ShaderNodeTexNoise")
ruido.noise_dimensions = "4D"
ruido.inputs["Scale"].default_value = 1.1
ruido.inputs["Detail"].default_value = 9
rel = nt.nodes.new("ShaderNodeBump")
rel.inputs["Strength"].default_value = 0.7
rel.inputs["Distance"].default_value = 0.5
nt.links.new(ruido.outputs["Fac"], rel.inputs["Height"])
nt.links.new(rel.outputs["Normal"], ba.inputs["Normal"])
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(geo.outputs["Position"], sep.inputs[0])
soma = nt.nodes.new("ShaderNodeMath"); soma.operation = "MULTIPLY_ADD"
nt.links.new(ruido.outputs["Fac"], soma.inputs[0]); soma.inputs[1].default_value = 5; nt.links.new(sep.outputs["Z"], soma.inputs[2])
rampa = nt.nodes.new("ShaderNodeMapRange")
rampa.inputs["From Min"].default_value, rampa.inputs["From Max"].default_value = 11.2, 13.5
nt.links.new(soma.outputs[0], rampa.inputs["Value"])
cor = nt.nodes.new("ShaderNodeMix"); cor.data_type = "RGBA"
cor.inputs["A"].default_value = (0.01, 0.16, 0.22, 1); cor.inputs["B"].default_value = (0.75, 0.9, 0.92, 1)
nt.links.new(rampa.outputs[0], cor.inputs["Factor"]); nt.links.new(cor.outputs["Result"], ba.inputs["Base Color"])


def onda(y, z, t):
    return 0.35 * math.sin(0.5 * y + t) + 0.2 * math.sin(1.3 * y - 1.7 * t + z) + 0.15 * math.sin(2.1 * z + 0.9 * y + 2 * t)


areia, bs = material("areia", (0.35, 0.22, 0.11), 0.55)
chao = grade("chao", 80, 200, lambda u, v: ((u - .5) * 24, v * 130 - 12, 0.12 * math.sin(9 * u * 6) * math.sin(v * 90)), areia)
tunica, _ = material("tunica", (0.32, 0.12, 0.05), 0.9)
pano, _ = material("pano", (0.55, 0.42, 0.28), 0.9)
madeira, _ = material("madeira", (0.12, 0.06, 0.03), 0.7)

# figura simples de costas: só para medir escala e tempo; não é o personagem final
bpy.ops.mesh.primitive_cone_add(radius1=0.62, radius2=0.26, depth=1.75, location=(0, 0, .87), vertices=48); bpy.context.object.data.materials.append(tunica)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.27, location=(0, 0, 1.92)); bpy.context.object.data.materials.append(pano)
bpy.ops.mesh.primitive_cylinder_add(radius=0.035, depth=2.7, location=(0.72, 0.05, 1.5), rotation=(0, .12, 0)); bpy.context.object.data.materials.append(madeira)
for o in list(cena.objects)[-3:]:
    for pol in o.data.polygons: pol.use_smooth = True

mundo = bpy.data.worlds.new("m"); cena.world = mundo; mundo.use_nodes = True
mundo.node_tree.nodes["Background"].inputs[0].default_value = (0.09, 0.14, 0.2, 1)
mundo.node_tree.nodes["Background"].inputs[1].default_value = 0.7
sol, _ = material("fim", (1, .7, .35), 1, 0, (1, .62, .25), 9)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 112, 9), rotation=(math.pi / 2, 0, 0)); bpy.context.object.scale = (16, 26, 1); bpy.context.object.data.materials.append(sol)
bpy.ops.object.light_add(type="AREA", location=(0, 16, 15), rotation=(math.radians(-50), 0, 0)); l = bpy.context.object.data; l.energy = 3500; l.size = 8; l.color = (1, .75, .45)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(35), 0.2, 0)); bpy.context.object.data.energy = 1.0; bpy.context.object.data.color = (.6, .75, 1)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); cena.collection.objects.link(cam); cena.camera = cam
cam.data.lens = 26; cam.data.sensor_fit = "HORIZONTAL"; cam.data.sensor_width = 24

r = cena.render
r.engine = "CYCLES"; cena.cycles.device = "CPU"; cena.cycles.samples = amostras; cena.cycles.use_denoising = True
cena.cycles.max_bounces = 4; r.resolution_x, r.resolution_y = larg, alt; r.image_settings.file_format = "PNG"
cena.view_settings.view_transform = "AgX"; r.use_persistent_data = True

for q in quadros:
    t = q / 24
    abre = min(1, t / 2.0); abre = abre * abre * (3 - 2 * abre)  # o mar abre em 2 s
    meio = 0.3 + 4.6 * abre
    for o in [o for o in cena.objects if o.name.startswith("parede")]: bpy.data.objects.remove(o)
    for lado in (-1, 1):
        def f(u, v, lado=lado):
            y, h = u * 125 - 10, v * 1.35
            z = min(h, 1) * (1.5 + 9.5 * abre)
            x = meio + 1.6 * (1 - min(h, 1)) ** 2 * 1.2 + onda(y, z, t * 2)
            if h > 1: x += (h - 1) * 60
            return (lado * x, y, z)
        grade(f"parede{lado}", 420, 70, f, agua)
    ruido.inputs["W"].default_value = t * 0.6
    cam.location = (0.0, -7.5 + 0.7 * t, 1.5); cam.rotation_euler = (math.radians(97), 0, 0)
    r.filepath = f"{saida}-{q:03d}.png"
    i = time.time(); bpy.ops.render.render(write_still=True); print("QUADRO", q, round(time.time() - i, 1), "s", flush=True)
