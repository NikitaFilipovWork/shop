"""Деталі для кімнати: форми з розгорткою під плитку, матеріали, готові моделі. 1 одиниця = 10 см; x праворуч, y вгору, z до глядача."""
import math, functools, bpy, bmesh, random
import numpy as np
from mathutils import Matrix, Vector, Euler
C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1))); CI = C.inverted()          # осі сайту -> Blender
rad = math.radians
def lin(h): return tuple(((c / 255) / 12.92 if c / 255 <= .04045 else ((c / 255 + .055) / 1.055) ** 2.4) for c in (int(h[i:i + 2], 16) for i in (1, 3, 5)))
def T(p=(0, 0, 0), ry=0, rx=0, rz=0): return Matrix.Translation(p) @ Matrix.Rotation(rad(ry), 4, 'Y') @ Matrix.Rotation(rad(rx), 4, 'X') @ Matrix.Rotation(rad(rz), 4, 'Z')
TEX, PH, OBJ = '', '', []                                              # папки задає room.py; OBJ — усе створене
MEAN = {}; MATS = {}
def image(n, data=False):
    i = bpy.data.images.get(n + '.png') or bpy.data.images.load(f'{TEX}/{n}.png'); i.colorspace_settings.name = 'Non-Color' if data else 'sRGB'
    if not data and n not in MEAN: a = np.array(i.pixels[:], 'f4').reshape(-1, 4)[::7, :3]; a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4); MEAN[n] = a.mean(0)
    return i
def mat(name, color=None, tex=None, size=10., rough=.6, bump=1., metal=0., emit=None, rmap=False, alpha=1., spec=.5, sheen=0):
    if name in MATS: return MATS[name]
    m = MATS[name] = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree; b = t.nodes['Principled BSDF']; b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal; b.inputs['Specular IOR Level'].default_value = spec; m['size'] = size
    if tex:
        im = image(tex); nd = t.nodes.new('ShaderNodeTexImage'); nd.image = im; uv = t.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UV0'; t.links.new(uv.outputs[0], nd.inputs[0])
        if color:
            k = np.clip(np.array(lin(color)) / MEAN[tex], 0, 1); mx = t.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1; mx.inputs[7].default_value = (*k, 1); t.links.new(nd.outputs[0], mx.inputs[6]); t.links.new(mx.outputs[2], b.inputs['Base Color'])
        else: t.links.new(nd.outputs[0], b.inputs['Base Color'])
        import os
        if bump and os.path.exists(f'{TEX}/{tex}_n.png'):
            n2 = t.nodes.new('ShaderNodeTexImage'); n2.image = image(tex + '_n', True); t.links.new(uv.outputs[0], n2.inputs[0]); nm = t.nodes.new('ShaderNodeNormalMap'); nm.uv_map = 'UV0'; nm.inputs[0].default_value = bump; t.links.new(n2.outputs[0], nm.inputs[1]); t.links.new(nm.outputs[0], b.inputs['Normal'])
    elif color: b.inputs['Base Color'].default_value = (*lin(color), 1)
    if emit: b.inputs['Emission Color'].default_value = (*lin(emit[0]), 1); b.inputs['Emission Strength'].default_value = emit[1]
    if alpha < 1: b.inputs['Alpha'].default_value = alpha
    return m
class At:                                                              # куди складати створене: група світла, щільність, річ
    group, dense, thing, M = 'props', 1., None, Matrix()
def add(bm, m, M=Matrix(), smooth=True, angle=40, solid=True, grain=None, uv=True, fit=False):
    s = m.get('size', 10.); lay = bm.loops.layers.uv.get('UV0') or bm.loops.layers.uv.new('UV0'); bm.normal_update()
    if solid:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bm.calc_volume(signed=True) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces)
    if uv:                                                            # коробкова розгортка: волокна вздовж grain
        P = np.array([v.co[:] for v in bm.verts]); g = grain if grain is not None else int(np.argmax(P.max(0) - P.min(0))); off = (random.random(), random.random()) if not fit else None
        for f in bm.faces:
            a = max(range(3), key=lambda i: abs(f.normal[i])); ax = [i for i in range(3) if i != a]
            if g in ax: ax = [g] + [i for i in ax if i != g]
            for l in f.loops: l[lay].uv = (l.vert.co[ax[0]] / s + off[0], l.vert.co[ax[1]] / s + off[1]) if off else tuple((l.vert.co[i] - P[:, i].min()) / max(1e-6, np.ptp(P[:, i])) for i in ax)
    bm.transform(C @ At.M @ M)
    for f in bm.faces: f.smooth = smooth
    me = bpy.data.meshes.new(m.name); bm.to_mesh(me); bm.free(); me.materials.append(m)
    if smooth and angle: me.set_sharp_from_angle(angle=rad(angle))
    o = bpy.data.objects.new(m.name, me); bpy.context.scene.collection.objects.link(o); return keep(o)
def keep(o): o['group'], o['dense'], o['thing'] = At.group, float(At.dense), At.thing or ''; OBJ.append(o); return o
def box(m, c, size, bevel=.06, ry=0, rx=0, rz=0, grain=None, seg=2):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size) * .45), segments=seg, affect='EDGES', profile=.5)
    return add(bm, m, T(c, ry, rx, rz), bool(bevel), 50, grain=grain if grain is not None else int(np.argmax(size)))
def lathe(m, prof, M=Matrix(), n=48, close=True, angle=40, along=False):
    prof = [Vector(p) for p in prof]; bm = bmesh.new(); lay = bm.loops.layers.uv.new('UV0'); s = m.get('size', 10.); L = [0]
    for a, b in zip(prof, prof[1:]): L.append(L[-1] + (b - a).length)
    R = max(p.x for p in prof); rings = [[bm.verts.new((p.x * math.sin(2 * math.pi * k / n), p.y, p.x * math.cos(2 * math.pi * k / n))) for k in range(n)] for p in prof]; w = max(1, round(2 * math.pi * R / s)) if 2 * math.pi * R > s else 2 * math.pi * R / s
    for i in range(len(rings) - 1):
        for k in range(n):
            f = bm.faces.new((rings[i][k], rings[i][(k + 1) % n], rings[i + 1][(k + 1) % n], rings[i + 1][k]))
            for l, q in zip(f.loops, ((k, i), (k + 1, i), (k + 1, i + 1), (k, i + 1))): l[lay].uv = (q[0] / n * w, L[q[1]] / s) if not along else (L[q[1]] / s + along, q[0] / n * w)
    if close:
        for r, p in ((rings[0], prof[0]), (rings[-1], prof[-1])):
            if p.x > 1e-4:
                f = bm.faces.new(r)
                for l in f.loops: l[lay].uv = (l.vert.co.x / s, l.vert.co.z / s)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges); return add(bm, m, M, True, angle, solid=close, uv=False)
def rod(m, a, b, r, r2=None, n=16, cap=.25):                           # палиця від a до b, м'які торці
    a, b = Vector(a), Vector(b); d = b - a; L = d.length; r2 = r2 if r2 is not None else r; e = min(cap * min(r, r2) + 1e-4, L * .2)
    return lathe(m, [(r * .75, 0), (r * .93, e * .3), (r, e), (r2, L - e), (r2 * .93, L - e * .3), (r2 * .75, L)], Matrix.Translation(a) @ Vector((0, 1, 0)).rotation_difference(d).to_matrix().to_4x4(), n, angle=60, along=random.random() + .01)
def tube(m, pts, r, n=8, M=Matrix(), closed=False):                    # гнучка трубка
    pts = [Vector(p) for p in pts]; bm = bmesh.new(); lay = bm.loops.layers.uv.new('UV0'); s = m.get('size', 10.); N = len(pts); up = None; rings = []; L = 0
    for i, p in enumerate(pts):
        t = ((pts[(i + 1) % N] - pts[i - 1]) if closed else (pts[min(i + 1, N - 1)] - pts[max(i - 1, 0)])).normalized()
        if up is None: up = t.orthogonal().normalized()
        up = (up - t * up.dot(t)).normalized(); q = t.cross(up); rr = r[i] if hasattr(r, '__len__') else r; rings.append([bm.verts.new(p + (up * math.cos(2 * math.pi * k / n) + q * math.sin(2 * math.pi * k / n)) * rr) for k in range(n)])
    if closed: rings.append(rings[0])
    for i, (a, b) in enumerate(zip(rings, rings[1:])):
        l_ = (pts[(i + 1) % N] - pts[i]).length
        for k in range(n):
            f = bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
            for l, (u, v) in zip(f.loops, ((k, 0), (k + 1, 0), (k + 1, 1), (k, 1))): l[lay].uv = ((L + v * l_) / s, u / n * .5)
        L += l_
    if not closed: bm.faces.new(rings[0]); bm.faces.new(rings[-1])
    return add(bm, m, M, True, 60, uv=False)
def sheet(m, P, M=Matrix(), solid=False, thick=0):                     # поверхня за сіткою точок
    bm = bmesh.new(); lay = bm.loops.layers.uv.new('UV0'); s = m.get('size', 10.); P = [[Vector(p) for p in r] for r in P]; V = [[bm.verts.new(p) for p in r] for r in P]; mid = len(P) // 2; mc = len(P[0]) // 2
    U = np.cumsum([0] + [(a - b).length for a, b in zip(P[mid][1:], P[mid])]); W = np.cumsum([0] + [(a[mc] - b[mc]).length for a, b in zip(P[1:], P)])
    for i in range(len(V) - 1):
        for k in range(len(V[0]) - 1):
            f = bm.faces.new((V[i][k], V[i][k + 1], V[i + 1][k + 1], V[i + 1][k]))
            for l, (a, b) in zip(f.loops, ((i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k))): l[lay].uv = (U[b] / s, W[a] / s)
    if thick: bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thick); solid = True
    return add(bm, m, M, True, 60, solid=solid, uv=False)
def rrect(w, h, r, n=6):                                              # прямокутник із круглими кутами
    out = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)): out += [(cx + r * math.cos(rad(a0 + 90 * k / n)), cy + r * math.sin(rad(a0 + 90 * k / n))) for k in range(n + 1)]
    return out
def prism(m, poly, h, M=Matrix(), bevel=.02, holes=(), seg=2, grain=None, fit=False):   # пласка фігура (x, z), товщина h угору
    bm = bmesh.new(); es = []
    for ring in (poly, *holes): vs = [bm.verts.new((x, 0, -z)) for x, z in ring]; es += [bm.edges.new((vs[i - 1], vs[i])) for i in range(len(vs))]
    bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=es); g = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:]); bmesh.ops.translate(bm, vec=(0, h, 0), verts=[v for v in g['geom'] if isinstance(v, bmesh.types.BMVert)]); bm.normal_update()
    if bevel: bmesh.ops.bevel(bm, geom=[e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > rad(50)], offset=min(bevel, h * .45), segments=seg, affect='EDGES', profile=.5)
    return add(bm, m, M, True, 40, grain=grain, fit=fit)
def ball(m, c, r, M=Matrix(), n=24): s = Vector(r) if hasattr(r, '__len__') else Vector((r, r, r)); bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=n, v_segments=n * 2 // 3, radius=1); bm.transform(Matrix.Rotation(rad(90), 4, 'X')); bmesh.ops.scale(bm, vec=s, verts=bm.verts); return add(bm, m, M @ Matrix.Translation(c), True, 0)
def cut(o, tool):                                                     # виріз
    md = o.modifiers.new('b', 'BOOLEAN'); md.object = tool; md.solver = 'EXACT'; md.operation = 'DIFFERENCE'; bake_mods(o); OBJ.remove(tool); bpy.data.objects.remove(tool); return o
def bake_mods(o):
    d = bpy.context.evaluated_depsgraph_get(); d.update(); me = bpy.data.meshes.new_from_object(o.evaluated_get(d)); o.modifiers.clear(); o.data = me; return o
def model(name, p, ry=0, k=10., remat=None, M=None, pick=None):         # готова модель Poly Haven
    old = set(bpy.data.objects); mo = set(bpy.data.materials); bpy.ops.import_scene.gltf(filepath=f'{PH}/{name}.glb'); new = [o for o in bpy.data.objects if o not in old]; ms = [o for o in new if o.type == 'MESH']; out = []
    for i, o in enumerate(ms):
        W = o.matrix_world.copy(); o.parent = None; o.data.transform(C @ At.M @ (M or T(p, ry)) @ Matrix.Scale(k, 4) @ CI @ W); o.matrix_world = Matrix()
        while len(o.data.uv_layers) > 1: o.data.uv_layers.remove(o.data.uv_layers[-1])
        if o.data.uv_layers: o.data.uv_layers[0].name = 'UV0'
        if remat:
            for j in range(len(o.data.materials)): o.data.materials[j] = remat[j] if isinstance(remat, (list, tuple)) else remat
        out.append(keep(o))
    for o in new:
        if o not in ms: bpy.data.objects.remove(o)
    return out
