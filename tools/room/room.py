"""Дитяча кімната з партою для сайту: геометрія, світло й запікання тіней у Blender (pip install bpy==4.5.18).
python room.py МОДЕЛІ КУДИ [preview|bake] — 1 одиниця = 10 см, осі як на сайті: x праворуч, y вгору, z до глядача."""
import sys, os, json, math, random
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector
MODELS, OUT, MODE = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else 'preview')
HERE = os.path.dirname(os.path.abspath(__file__)); os.makedirs(OUT, exist_ok=True)
C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))                       # осі сайту -> Blender
bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene; GROUPS = {}
rnd = random.Random(7)

def lin(h): return tuple(((c / 255) / 12.92 if c / 255 <= .04045 else ((c / 255 + .055) / 1.055) ** 2.4) for c in (int(h[i:i + 2], 16) for i in (1, 3, 5))) + (1,)
MATS = {}
def mat(name, color=None, build=None):
    if name in MATS: return MATS[name]
    m = MATS[name] = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']; b.inputs['Roughness'].default_value = 1; b.inputs['Specular IOR Level'].default_value = 0
    if color: b.inputs['Base Color'].default_value = lin(color)
    if build: build(m.node_tree, b)
    return m
def wood(a, b, axis, scale=1.):                                      # світла береза: волокна вздовж осі
    def f(t, bsdf):
        n = t.nodes; co = n.new('ShaderNodeTexCoord'); mp = n.new('ShaderNodeMapping'); s = [3.2 * scale] * 3; s[axis] = .16 * scale; mp.inputs['Scale'].default_value = s
        nz = n.new('ShaderNodeTexNoise'); nz.inputs['Detail'].default_value = 7; nz.inputs['Distortion'].default_value = .5; r = n.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position = .34; r.color_ramp.elements[1].position = .68; r.color_ramp.elements[0].color = lin(a); r.color_ramp.elements[1].color = lin(b)
        t.links.new(co.outputs['Object'], mp.inputs[0]); t.links.new(mp.outputs[0], nz.inputs['Vector']); t.links.new(nz.outputs[0], r.inputs[0]); t.links.new(r.outputs[0], bsdf.inputs['Base Color'])
    return f
def planks(t, bsdf):                                                 # підлога
    wood('#d9bd97', '#ecd8b8', 0, .9)(t, bsdf); n = t.nodes; ramp = next(x for x in n if x.type == 'VALTORGB'); co = next(x for x in n if x.type == 'TEX_COORD')
    br = n.new('ShaderNodeTexBrick'); br.inputs['Scale'].default_value = 1; br.inputs['Brick Width'].default_value = 11; br.inputs['Row Height'].default_value = 1.35; br.inputs['Mortar Size'].default_value = .02; br.inputs['Mortar Smooth'].default_value = .3; br.offset = .37
    br.inputs['Color1'].default_value = (.86, .86, .86, 1); br.inputs['Color2'].default_value = (1, 1, 1, 1); br.inputs['Mortar'].default_value = (.45, .4, .36, 1); mx = n.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1
    t.links.new(co.outputs['Object'], br.inputs[0]); t.links.new(ramp.outputs[0], mx.inputs[6]); t.links.new(br.outputs[0], mx.inputs[7]); t.links.new(mx.outputs[2], bsdf.inputs['Base Color'])
def squared(t, bsdf):                                                # аркуш зошита в клітинку
    n = t.nodes; co = n.new('ShaderNodeTexCoord'); mp = n.new('ShaderNodeMapping'); mp.inputs['Rotation'].default_value = (0, 0, math.radians(-6)); br = n.new('ShaderNodeTexBrick'); br.offset = 0
    for k, v in (('Scale', 1), ('Brick Width', .1), ('Row Height', .1), ('Mortar Size', .0045), ('Mortar Smooth', 0)): br.inputs[k].default_value = v
    br.inputs['Color1'].default_value = br.inputs['Color2'].default_value = lin('#fdfdfb'); br.inputs['Mortar'].default_value = lin('#a9bfe6'); t.links.new(co.outputs['Object'], mp.inputs[0]); t.links.new(mp.outputs[0], br.inputs[0]); t.links.new(br.outputs[0], bsdf.inputs['Base Color'])
def holes(t, bsdf):                                                  # перфопанель: отвори що 3 см
    n = t.nodes; co = n.new('ShaderNodeTexCoord'); sc = n.new('ShaderNodeVectorMath'); sc.operation = 'DIVIDE'; sc.inputs[1].default_value = (.3, 1, .3); fr = n.new('ShaderNodeVectorMath'); fr.operation = 'FRACTION'; sb = n.new('ShaderNodeVectorMath'); sb.operation = 'SUBTRACT'; sb.inputs[1].default_value = (.5, 0, .5)
    ml = n.new('ShaderNodeVectorMath'); ml.operation = 'MULTIPLY'; ml.inputs[1].default_value = (1, 0, 1); ln = n.new('ShaderNodeVectorMath'); ln.operation = 'LENGTH'; r = n.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position = .13; r.color_ramp.elements[1].position = .17; r.color_ramp.elements[0].color = lin('#8f97b8'); r.color_ramp.elements[1].color = lin('#f6f7fb')
    for a, b in ((co.outputs['Object'], sc), (sc.outputs[0], fr), (fr.outputs[0], sb), (sb.outputs[0], ml), (ml.outputs[0], ln)): t.links.new(a, b.inputs[0])
    t.links.new(ln.outputs['Value'], r.inputs[0]); t.links.new(r.outputs[0], bsdf.inputs['Base Color'])

def add(bm, group, m, smooth=False, solid=True):
    bm.transform(C)
    bm.normal_update()
    if solid:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bm.calc_volume(signed=True) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces)      # інакше предмет вивернутий і запікається чорним
    for f in bm.faces: f.smooth = smooth
    me = bpy.data.meshes.new(group); bm.to_mesh(me); bm.free(); me.materials.append(m); o = bpy.data.objects.new(group, me); scene.collection.objects.link(o); GROUPS.setdefault(group, []).append(o); return o
def box(group, m, c, size, bevel=.06, ry=0, rz=0, rx=0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size) * .45), segments=3, affect='EDGES', profile=.5)
    bm.transform(Matrix.Translation(c) @ Matrix.Rotation(math.radians(ry), 4, 'Y') @ Matrix.Rotation(math.radians(rx), 4, 'X') @ Matrix.Rotation(math.radians(rz), 4, 'Z')); o = add(bm, group, m, bool(bevel))
    if bevel: o.data.set_sharp_from_angle(angle=math.radians(50))
    return o
def lathe(group, m, prof, at=(0, 0, 0), n=48, T=None):
    bm = bmesh.new(); rings = [[bm.verts.new((r * math.sin(2 * math.pi * k / n), y, r * math.cos(2 * math.pi * k / n))) for k in range(n)] for r, y in prof]
    for a, b in zip(rings, rings[1:]):
        for k in range(n): bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    for r in (rings[0], rings[-1]):
        if prof[0 if r is rings[0] else -1][0] > 1e-4 and T != 'open': bm.faces.new(r)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bm.transform(Matrix.Translation(at)); o = add(bm, group, m, True); o.data.set_sharp_from_angle(angle=math.radians(40)); return o
def rod(group, m, a, b, r, r2=None, n=20):
    a, b = Vector(a), Vector(b); d = b - a; bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r2 or r, depth=d.length); bm.transform(Matrix.Translation((a + b) / 2) @ Vector((0, 0, 1)).rotation_difference(d).to_matrix().to_4x4()); o = add(bm, group, m, True); o.data.set_sharp_from_angle(angle=math.radians(50)); return o
def tube(group, m, pts, r, n=12):
    for a, b in zip(pts, pts[1:]): rod(group, m, a, b, r, n=n)
def sheet(group, m, P):                                              # тонка поверхня за сіткою точок
    bm = bmesh.new(); V = [[bm.verts.new(p) for p in row] for row in P]
    for a, b in zip(V, V[1:]):
        for k in range(len(a) - 1): bm.faces.new((a[k], a[k + 1], b[k + 1], b[k]))
    return add(bm, group, m, True, False)

WHITE = mat('white', '#f7f7f5'); WALL = mat('wall', '#e8edfb'); INK = mat('ink', '#2a3183'); BIRCH = mat('birch', build=wood('#dcbf98', '#f0dfc3', 0)); BIRCHV = mat('birchv', build=wood('#dcbf98', '#f0dfc3', 2)); BIRCHZ = mat('birchz', build=wood('#dcbf98', '#f0dfc3', 1))
PINK, MINT, YELLOW, SKY, LILAC = (mat(n, c) for n, c in (('pink', '#f5bccb'), ('mint', '#b4e2d0'), ('yellow', '#ffe391'), ('sky', '#b5d6f4'), ('lilac', '#cbc4f0'))); METAL = mat('metal', '#c9ccd6')
Z0, X0, X1, ZF, H = -6., -17., 17., 17., 34.                         # задня стіна, бокові, передній край, висота
# --- стіни й підлога
box('back', WALL, (0, H / 2, Z0 - .5), (X1 - X0 + 2, H, 1), 0)
box('floor', mat('floor', build=planks), (0, -.5, (Z0 + ZF) / 2), (X1 - X0, 1, ZF - Z0), 0)
wz0, wz1, wy0, wy1 = -3.6, 6.4, 8.4, 20.5                            # вікно в лівій стіні
for z0, z1, y0, y1 in ((Z0, wz0, 0, H), (wz1, ZF, 0, H), (wz0, wz1, 0, wy0), (wz0, wz1, wy1, H)): box('sides', WALL, (X0 - .75, (y0 + y1) / 2, (z0 + z1) / 2), (1.5, y1 - y0, z1 - z0), 0)
for y0, y1, z0, z1 in ((0, 60, ZF, 70), (H, 60, Z0 - 1, ZF)): box('occ', WALL, (X0 - .75, (y0 + y1) / 2, (z0 + z1) / 2), (1.5, y1 - y0, z1 - z0), 0)   # щоб сонце йшло лише крізь вікно
GROUPS.pop('occ')
box('sides', WALL, (X1 + .5, H / 2, (Z0 + ZF) / 2), (1, H, ZF - Z0), 0)
box('props', WHITE, (0, .55, Z0 + .08), (X1 - X0, 1.1, .16), .05)
box('props', WHITE, (X0 + .08, .55, (Z0 + ZF) / 2), (.16, 1.1, ZF - Z0), .05); box('props', WHITE, (X1 - .08, .55, (Z0 + ZF) / 2), (.16, 1.1, ZF - Z0), .05)
xw = X0 - .7
for y in (wy0 + .2, wy1 - .2, 15.4): box('props', WHITE, (xw, y, (wz0 + wz1) / 2), (.45, .42, wz1 - wz0), .06)
for z in (wz0 + .2, wz1 - .2, (wz0 + wz1) / 2): box('props', WHITE, (xw, (wy0 + wy1) / 2, z), (.45, wy1 - wy0, .42), .06)
box('props', WHITE, (X0 + .35, wy0 - .15, (wz0 + wz1) / 2), (2.2, .3, wz1 - wz0 + 1.2), .08)     # підвіконня
rod('props', INK, (X0 + .75, 21.9, wz0 - 2.0), (X0 + .75, 21.9, wz1 + 3.2), .11)
for z0, z1, s in ((wz0 - 1.8, wz0 + .5, 1), (wz1 + .2, wz1 + 3.0, 2)):                           # штори
    sheet('props', SKY, [[(X0 + .75 + math.sin(u * 27 + s) * .26 * (.75 + .25 * v) + math.sin(u * 11 + v * 2) * .08, 21.9 - v * 18.6, z0 + (z1 - z0) * u) for u in np.linspace(0, 1, 90)] for v in np.linspace(0, 1, 16)])
# --- парта
box('desk', BIRCH, (0, 6.88, -3.05), (13.4, .3, 5.8), .07)
for x in (-6.2, 6.2):
    for z in (-5.5, -.6): rod('props', INK, (x * .985, 6.75, z), (x * 1.04, .0, z * 1.0 + (.12 if z > -3 else -.05)), .2, .13)
box('props', WHITE, (0, 6.3, -5.5), (12, .85, .16), .04); box('props', WHITE, (4.3, 5.85, -3.0), (3.6, 1.7, 5.0), .08)
for y in (6.25, 5.45): box('props', WHITE, (4.3, y, -.46), (3.4, .72, .12), .05); lathe('props', INK, [(0, 0), (.16, 0), (.16, .02), (0, .02)], (4.3, y, -.36)); rod('props', INK, (4.3, y, -.42), (4.3, y, -.22), .13)
# зошит
box('desk', mat('squared', build=squared), (-1.35, 7.09, -2.1), (4.3, .1, 2.95), .03, ry=6)
R6 = Matrix.Rotation(math.radians(6), 4, 'Y'); g = Matrix.Translation((-1.35, 0, -2.1)) @ R6
box('desk', mat('fold', '#c9d0e4'), g @ Vector((0, 7.139, 0)), (.03, .012, 2.93), 0, ry=6); box('desk', mat('margin', '#ef9aa6'), g @ Vector((1.78, 7.139, 0)), (.014, .008, 2.93), 0, ry=6); box('desk', mat('margin', '#ef9aa6'), g @ Vector((-1.78, 7.139, 0)), (.014, .008, 2.93), 0, ry=6)
# книжки під лампою
for i, (m, w, d, h, a) in enumerate(((LILAC, 2.1, 1.55, .34, 4), (YELLOW, 1.95, 1.45, .26, -5), (MINT, 1.8, 1.35, .3, 7))):
    y = 7.04 + sum((.34, .26, .3)[:i]); c = (-5.55, y + h / 2, -4.75); box('desk', m, c, (w, h, d), .05, ry=a); q = Matrix.Rotation(math.radians(a), 4, 'Y'); box('desk', WHITE, Vector(c) + q @ Vector((.03, 0, .03)), (w - .02, h - .09, d), .01, ry=a)
# лампа на книжках не стоїть: поруч, на краю
L = (-6.05, 7.03, -2.95); lathe('props', INK, [(0, 0), (.62, 0), (.62, .1), (.55, .17), (0, .17)], L); J1 = Vector((-6.15, 10.0, -3.5)); J2 = Vector((-5.0, 11.35, -3.6)); rod('props', INK, (L[0], L[1] + .1, L[2]), J1, .06); rod('props', INK, J1, J2, .06)
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=.13); bm.transform(Matrix.Translation(J1)); add(bm, 'props', INK, True)
sh = bmesh.new(); prof = [(.0001, .35), (.16, .35), (.2, .3), (.24, .1), (.45, -.25), (.72, -.75), (.69, -.75), (.42, -.24), (.2, .06), (.0001, .1)]; n = 40; rings = [[sh.verts.new((r * math.sin(2 * math.pi * k / n), y, r * math.cos(2 * math.pi * k / n))) for k in range(n)] for r, y in prof]
for a, b in zip(rings, rings[1:]):
    for k in range(n): sh.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
bmesh.ops.remove_doubles(sh, verts=sh.verts, dist=1e-3); sh.transform(Matrix.Translation(J2) @ Matrix.Rotation(math.radians(24), 4, 'Z')); add(sh, 'props', INK, True)
# --- полиця, панель, гачки
box('desk', BIRCH, (0, 11.52, -4.95), (10.2, .24, 2.05), .05)
for x in (-4.2, 4.2): box('props', INK, (x, 11.28, -5.0), (.12, .22, 1.8), .03); box('props', INK, (x, 10.75, -5.92), (.12, 1.3, .1), .03)
box('desk', BIRCHV, (4.93, 12.06, -4.95), (.18, .95, 1.6), .05)
box('desk', mat('holes', build=holes), (9.9, 13.2, -5.82), (6.0, 4.6, .14), .04)
for x in (8.55, 10.05): rod('props', INK, (x, 14.5, -5.8), (x, 14.55, -5.25), .035); rod('props', INK, (x, 14.55, -5.25), (x, 14.7, -5.22), .035)
box('props', INK, (-8.9, 14.75, -5.93), (.9, .3, .12), .05); rod('props', INK, (-8.9, 14.72, -5.9), (-8.9, 14.72, -5.45), .07)
box('desk', YELLOW, (11.55, 14.35, -5.74), (.95, .95, .012), 0, rz=-5); box('desk', PINK, (11.75, 13.15, -5.735), (.95, .95, .012), 0, rz=6); box('desk', SKY, (11.45, 12.0, -5.74), (.95, .95, .012), 0, rz=-2)
for x, y in ((11.55, 14.75), (11.75, 13.55), (11.45, 12.4)): lathe('props', INK, [(0, 0), (.07, 0), (.07, .05), (0, .05)], (x, y, -5.7))
# рослина на панелі/полиці
P0 = (4.35, 11.64, -4.75); lathe('props', WHITE, [(0, 0), (.36, 0), (.5, .85), (.46, .85), (.42, .72), (0, .72)], P0)
LEAF = mat('leaf', '#7fb894')
for i in range(17):
    a = i * 2.4; r = .55 + .35 * rnd.random(); h = .55 + rnd.random() * .85; d = Vector((math.sin(a), 0, math.cos(a))); s = Vector((math.cos(a), 0, -math.sin(a))); base = Vector(P0) + Vector((0, .7, 0)); rows = []
    for t in np.linspace(0, 1, 9): c = base + d * (r * t ** 1.3) + Vector((0, h * math.sin(t * 1.9), 0)); w = .17 * math.sin(math.pi * min(1, t * .93 + .07)) + .004; rows.append([c - s * w + Vector((0, .04, 0)), c, c + s * w + Vector((0, .04, 0))])
    if (base + d * r).z > -5.85: sheet('props', LEAF, rows)
# гірлянда з кольорового паперу
A, B, sag = Vector((-15.5, 20.9, -5.8)), Vector((15.5, 20.9, -5.8)), 2.6; f = lambda t: A.lerp(B, t) - Vector((0, sag * 4 * t * (1 - t), 0)); tube('props', WHITE, [f(t) for t in np.linspace(0, 1, 40)], .025, 8)
for i in range(15):
    t = (i + .5) / 15; p, q = f(t - .023), f(t + .023); m = (PINK, MINT, YELLOW, SKY, LILAC)[i % 5]; tip = (p + q) / 2 - Vector((rnd.uniform(-.1, .1), 1.75, -.0)) + Vector((0, 0, .16)); sheet('props', m, [[p.lerp(tip, v) + (q - p) * u * (1 - v) for u in np.linspace(0, 1, 5)] for v in np.linspace(0, .999, 6)])
# --- лавка, стілець, килим
box('desk', BIRCH, (10.9, 4.3, -4.05), (5.2, .28, 2.9), .07)
for x in (8.7, 13.1):
    for z in (-5.15, -2.95): rod('props', INK, (x, 4.2, z), (x + (.25 if x > 10 else -.25), 0, z), .15, .1)
S = Matrix.Translation((-10.6, 0, -1.2)) @ Matrix.Rotation(math.radians(58), 4, 'Y')
PLY = mat('ply', '#ead3ad')
def seat(m, P): sheet('props', m, [[S @ Vector(p) for p in r] for r in P])
for k in (0, .12): seat(PLY, [[(x, 4.3 - k - .12 * math.sin(math.pi * v) * (1 - (x / 1.9) ** 2), 1.7 - 3.4 * v) for x in np.linspace(-1.9, 1.9, 12)] for v in np.linspace(0, 1, 12)]); seat(PLY, [[(x, 6.2 + 1.9 * v, -1.85 - .35 * v + .3 * (x / 1.8) ** 2 - k) for x in np.linspace(-1.8, 1.8, 14)] for v in np.linspace(0, 1, 10)])
for x in (-1.55, 1.55): rod('props', INK, S @ Vector((x, 4.2, 1.35)), S @ Vector((x * 1.12, 0, 1.6)), .13, .1); rod('props', INK, S @ Vector((x, 4.2, -1.4)), S @ Vector((x * 1.12, 0, -1.8)), .13, .1); rod('props', INK, S @ Vector((x * .8, 4.2, -1.5)), S @ Vector((x * .8, 7.8, -2.15)), .1)
RUG = mat('rug', '#c5cdef'); lathe('props', RUG, [(0, .0), (6.3, .0), (6.42, .06), (6.35, .13), (0, .13)], (1.2, 0, 5.2), 96); lathe('props', mat('rug2', '#eef0fb'), [(5.55, .13), (5.55, .145), (5.8, .145), (5.8, .13)], (1.2, 0, 5.2), 96, 'open')
# паперовий літачок
PL = Matrix.Translation((-12.0, 16.4, -3.9)) @ Matrix.Rotation(math.radians(35), 4, 'Y') @ Matrix.Rotation(math.radians(14), 4, 'Z') @ Matrix.Rotation(math.radians(12), 4, 'X')
bm = bmesh.new(); V = [bm.verts.new(PL @ Vector(p)) for p in ((1.6, 0, 0), (-1.2, .12, .95), (-1.2, .06, .1), (-1.2, -.5, 0), (-1.2, .06, -.1), (-1.2, .12, -.95))]
for t in ((0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)): bm.faces.new([V[i] for i in t])
add(bm, 'props', WHITE, False, False)

# --- товари: стоять у справжньому розмірі, дають тінь
ROT = lambda rs: __import__('functools').reduce(lambda m, r: Matrix.Rotation(math.radians(r[1]), 4, r[0].upper()) @ m, rs, Matrix())
places, goods = {}, []
for slug, g in json.load(open(HERE + '/goods.json')).items():
    before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=f'{MODELS}/{slug}.glb'); new = [o for o in bpy.data.objects if o not in before]; meshes = [o for o in new if o.type == 'MESH']; R = ROT(g['rot']); Ci = C.inverted()
    pts = np.array([(R @ Ci @ o.matrix_world @ v.co)[:] for o in meshes for v in o.data.vertices]); lo, hi = pts.min(0), pts.max(0)
    if 'at' in g: x, y, z = g['at']; p = (x - (lo[0] + hi[0]) / 2, y - lo[1], z - (lo[2] + hi[2]) / 2)
    else: x, y, z = g['top']; p = (x - (lo[0] + hi[0]) / 2, y - hi[1], z - (lo[2] + hi[2]) / 2)
    M = C @ Matrix.Translation(p) @ R @ Ci
    for o in new:
        if o.parent is None: o.matrix_world = M @ o.matrix_world
    q = R.to_quaternion(); places[slug] = {'position': [round(v, 4) for v in p], 'quaternion': [round(v, 5) for v in (q.x, q.y, q.z, q.w)]}; goods += meshes
json.dump(places, open(OUT + '/places.json', 'w'), indent=1)

# --- світло: сонце крізь вікно й м'яке небо спереду
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 5.2; sun.color = (1, .9, .76); sun.angle = math.radians(1.6); so = bpy.data.objects.new('sun', sun); scene.collection.objects.link(so); so.rotation_mode = 'QUATERNION'; so.rotation_quaternion = (C @ Vector((1, -.42, -.36, 0))).to_3d().to_track_quat('-Z', 'Y')
w = bpy.data.worlds.new('w'); scene.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.93, .96, 1, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .92
scene.render.engine = 'CYCLES'; cy = scene.cycles; cy.device = 'CPU'; cy.max_bounces = 6; cy.diffuse_bounces = 5; scene.view_settings.view_transform = 'Standard'
def look(img):                                                       # лінійне світло -> екран: м'яко стискаємо найяскравіше
    x = np.maximum(img, 0) * EXPOSURE; k = .72; y = np.where(x > k, k + (1 - k) * (1 - np.exp(-(x - k) / (1 - k))), x); return np.where(y <= .0031308, y * 12.92, 1.055 * np.maximum(y, 1e-9) ** (1 / 2.4) - .055)
EXPOSURE = 1.15
import cv2
if MODE == 'preview':
    cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); scene.collection.objects.link(co); scene.camera = co; cy.samples = 40; cy.use_denoising = True; scene.render.resolution_x, scene.render.resolution_y = 960, 540; cam.sensor_fit = 'VERTICAL'; cam.angle = math.radians(30)
    views = json.load(open(HERE + '/../../frontend/src/demo/room/views.json')); pick = sys.argv[4:] or list(views)
    for name in pick:
        v = views[name]; t = Vector(v['target']); a, e = math.radians(v['yaw']), math.radians(v['pitch']); w_, h_ = v['fit']; d = max(h_ / 2, w_ / 2 / (960 / 540)) / math.tan(math.radians(15)); p = t + Vector((math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))) * d
        co.matrix_world = Matrix.Translation(C @ p) @ (C.to_3x3() @ (t - p)).to_track_quat('-Z', 'Y').to_matrix().to_4x4()
        scene.render.image_settings.file_format = 'OPEN_EXR'; scene.render.filepath = f'{OUT}/{name}.exr'; bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(f'{OUT}/{name}.exr'); a_ = np.array(im.pixels[:], 'f4').reshape(im.size[1], im.size[0], 4)[::-1, :, :3]; cv2.imwrite(f'{OUT}/{name}.png', (look(a_)[..., ::-1] * 255).clip(0, 255))

if MODE == 'bake':                                                   # світло кожної групи -> одна картинка
    SIZE = {'back': 1024, 'sides': 1024, 'floor': 2048, 'desk': 2048, 'props': 2048}; cy.samples = int(os.environ.get('SAMPLES', 256)); cy.use_adaptive_sampling = False
    inside = {'back': lambda n: n.y < -.9, 'floor': lambda n: n.z > .9, 'sides': lambda n: abs(n.x) > .9 or abs(n.y) > .9 or abs(n.z) > .9}
    for name, objs in GROUPS.items():
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs: o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.join(); o = bpy.context.object; o.name = name
        bm = bmesh.new(); bm.from_mesh(o.data); drop = []
        for f in bm.faces:
            c, n = f.calc_center_median(), f.normal
            if name in ('back', 'floor') and not inside[name](n): drop.append(f)
            if name == 'sides' and (abs(c.x) > 17.8 or c.z > H - .1 or c.z < .01 or (abs(n.y) > .9 and (c.y < -16.9 or c.y > 5.9)) or (n.x < -.9 and c.x < 0) or (n.x > .9 and c.x > 0)): drop.append(f)
        bmesh.ops.delete(bm, geom=drop, context='FACES'); bm.to_mesh(o.data); bm.free()
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=.002, scale_to_bounds=False); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(rotate=True, margin=.002, shape_method='CONVEX'); bpy.ops.object.mode_set(mode='OBJECT')
        img = bpy.data.images.new(name, SIZE[name], SIZE[name], float_buffer=True, alpha=False)
        for m in o.data.materials: nd = m.node_tree.nodes.new('ShaderNodeTexImage'); nd.image = img; m.node_tree.nodes.active = nd
        n = SIZE[name]; buf = lambda i: np.array(i.pixels[:], 'f4').reshape(n, n, 4)[..., :3]
        bpy.ops.object.bake(type='COMBINED', pass_filter={'DIRECT', 'INDIRECT', 'DIFFUSE', 'EMIT'}, margin=0); raw = buf(img); full = cy.samples; cy.samples = 8
        bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, margin=0); alb = buf(img); cy.samples = full; print('BAKED', name, flush=True)
        # порожні місця розгортки (і те, що сховано під речами) — кольором найближчого сусіда, щоб на стиках не було чорних ліній
        def fill(a, hole): _, lab = cv2.distanceTransformWithLabels(hole.astype('u1'), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL); idx = np.zeros(lab.max() + 1, int); ok = ~hole; idx[lab[ok]] = np.flatnonzero(ok.ravel()); return a.reshape(-1, 3)[idx[lab]]
        empty = alb.sum(2) < 1e-3; dark = empty | (raw.sum(2) < .07 * alb.sum(2)); ring = cv2.dilate(dark.astype('u1'), np.ones((3, 3), 'u1')) > 0; near = cv2.distanceTransform(ring.astype('u1'), cv2.DIST_L2, 5) < 2.6
        raw = fill(raw, dark | (ring & near)); alb = fill(alb, dark | (ring & near))
        def image(k, a): i = bpy.data.images.new(k, n, n, float_buffer=True); i.pixels.foreach_set(np.dstack([a, np.ones((n, n), 'f4')]).astype('f4').ravel()); i.update(); i.pack(); return i
        sc = bpy.data.scenes.new('dn'); sc.use_nodes = True; t = sc.node_tree; t.nodes.clear(); d = t.nodes.new('CompositorNodeDenoise'); d.use_hdr = True; d.prefilter = 'NONE'; out = t.nodes.new('CompositorNodeComposite'); t.links.new(d.outputs[0], out.inputs[0])
        nm = np.zeros((n, n, 3), 'f4'); nm[..., 2] = 1
        for k, arr in (('Image', raw), ('Albedo', alb), ('Normal', nm)): i = t.nodes.new('CompositorNodeImage'); i.image = image(name + k, arr); t.links.new(i.outputs[0], d.inputs[k])
        sc.render.resolution_x = sc.render.resolution_y = n; sc.render.image_settings.file_format = 'OPEN_EXR'; sc.render.filepath = f'{OUT}/{name}.exr'; sc.camera = bpy.data.objects.new('dc', bpy.data.cameras.new('dc')); sc.collection.objects.link(sc.camera); bpy.ops.render.render(write_still=True, scene='dn'); bpy.data.scenes.remove(sc)
        im = bpy.data.images.load(f'{OUT}/{name}.exr'); a = buf(im)
        if abs(a.mean() - raw.mean()) > .1 * raw.mean(): print('ДЕНОЙЗ НЕ СПРАЦЮВАВ', name); a = raw
        cv2.imwrite(f'{OUT}/{name}.png', (look(a[::-1, :, :3])[..., ::-1] * 255 + np.random.default_rng(1).uniform(-.5, .5, (n, n, 1)) + .5).clip(0, 255).astype('u1'))
    for name in GROUPS:                                              # вузол = група, картинка = світло
        o = bpy.data.objects[name]; m = bpy.data.materials.new('b_' + name); m.use_nodes = True; tx = m.node_tree.nodes.new('ShaderNodeTexImage'); tx.image = bpy.data.images.load(f'{OUT}/{name}.png'); m.node_tree.links.new(tx.outputs[0], m.node_tree.nodes['Principled BSDF'].inputs['Base Color']); o.data.materials.clear(); o.data.materials.append(m)
        for p in o.data.polygons: p.material_index = 0
    bpy.ops.object.select_all(action='DESELECT')
    for name in GROUPS: bpy.data.objects[name].select_set(True)
    bpy.ops.export_scene.gltf(filepath=f'{OUT}/room_raw.glb', use_selection=True, export_normals=False, export_yup=True)
