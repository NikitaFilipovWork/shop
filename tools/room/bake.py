"""Світло кімнати -> картинки: python bake.py КУДИ (SAMPLES=64). Рисунок матеріалів і світло лежать окремо: зблизька дерево лишається чітким."""
import sys, os, json, math, time; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bpy, bmesh, cv2; import numpy as np; from mathutils import Matrix, Vector; from mathutils.bvhtree import BVHTree; from kit import C, CI, lin
OUT = sys.argv[1]; bpy.ops.wm.open_mainfile(filepath=os.path.abspath(OUT + '/room.blend')); scene = bpy.context.scene; cy = scene.cycles; INFO = json.load(open(OUT + '/scene.json'))
SIZE = {'floor': 2048, 'shell': 2048, 'desk': 2048, 'props': 2048, 'goods': 2048, 'soon': 2048}; RANGE = 6.; k = float(os.environ.get('SIZE', 1)); SIZE = {a: int(b * k) for a, b in SIZE.items()}
cy.samples = int(os.environ.get('SAMPLES', 64)); cy.use_adaptive_sampling = False; cy.use_denoising = False
WHERE = {'trim': 'shell'}
for m in bpy.data.materials:                                          # для світла потрібне лише розсіяне відбиття
    if not m.use_nodes or 'Principled BSDF' not in m.node_tree.nodes: continue
    b = m.node_tree.nodes['Principled BSDF']; m['metal'] = b.inputs['Metallic'].default_value; m['trans'] = b.inputs['Transmission Weight'].default_value; m['alpha'] = b.inputs['Alpha'].default_value
    m['cut'] = json.dumps([[l.from_node.name, l.from_socket.name, l.to_socket.name] for i in ('Metallic', 'Normal', 'Alpha', 'Transmission Weight') for l in list(b.inputs[i].links)])
    for i in ('Metallic', 'Normal', 'Transmission Weight'):
        for l in list(b.inputs[i].links): m.node_tree.links.remove(l)
    b.inputs['Metallic'].default_value = 0; b.inputs['Transmission Weight'].default_value = 0
groups, names = {}, ['']
for o in [o for o in scene.objects if o.type == 'MESH' and 'group' in o]:
    g = WHERE.get(o['group'], o['group']); groups.setdefault(g, []).append(o); me = o.data
    if o['thing'] and o['thing'] not in names: names.append(o['thing'])
    u = [l.name for l in me.uv_layers]
    if 'UV0' not in u: me.uv_layers.new(name='UV0')
    for l in [l for l in me.uv_layers if l.name != 'UV0']: me.uv_layers.remove(me.uv_layers[l.name])
    for a in [a.name for a in me.color_attributes]: me.color_attributes.remove(me.color_attributes[a])
    me.attributes.new('gid', 'INT', 'FACE').data.foreach_set('value', [names.index(o['thing'])] * len(me.polygons)); me.attributes.new('dense', 'FLOAT', 'FACE').data.foreach_set('value', [o['dense']] * len(me.polygons)); me.uv_layers.new(name='UV1')
def fill(a, hole): _, lab = cv2.distanceTransformWithLabels(hole.astype('u1'), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL); idx = np.zeros(lab.max() + 1, int); ok = ~hole; idx[lab[ok]] = np.flatnonzero(ok.ravel()); return a.reshape(-1, 3)[idx[lab]]
def denoise(name, raw):
    n = raw.shape[0]; i = bpy.data.images.new(name + 'raw', n, n, float_buffer=True); i.pixels.foreach_set(np.dstack([raw, np.ones((n, n), 'f4')]).astype('f4').ravel()); i.update(); i.pack()
    sc = bpy.data.scenes.new('dn'); sc.use_nodes = True; t = sc.node_tree; t.nodes.clear(); d = t.nodes.new('CompositorNodeDenoise'); d.use_hdr = True; d.prefilter = 'NONE'; out = t.nodes.new('CompositorNodeComposite'); im = t.nodes.new('CompositorNodeImage'); im.image = i; t.links.new(im.outputs[0], d.inputs['Image']); t.links.new(d.outputs[0], out.inputs[0])
    sc.render.resolution_x = sc.render.resolution_y = n; sc.render.image_settings.file_format = 'OPEN_EXR'; sc.render.filepath = f'{OUT}/light-{name}.exr'; sc.camera = bpy.data.objects.new('dc', bpy.data.cameras.new('dc')); sc.collection.objects.link(sc.camera); bpy.ops.render.render(write_still=True, scene='dn'); bpy.data.scenes.remove(sc)
    a = np.array(bpy.data.images.load(f'{OUT}/light-{name}.exr').pixels[:], 'f4').reshape(n, n, 4)[..., :3]
    if abs(a.mean() - raw.mean()) > .1 * raw.mean(): print('ДЕНОЙЗ НЕ СПРАЦЮВАВ', name, flush=True); a = raw
    return a
TREE = None
def shy(me, h, rings=2):
    """Складки й ребра: грань ховаємо, лише якщо сховані й усі її сусіди (у два кола), інакше в тканині лишаються дірки."""
    co = np.empty(len(me.vertices) * 3, 'f4'); me.vertices.foreach_get('co', co); _, weld = np.unique(np.round(co.reshape(-1, 3) / 2e-3).astype('i8'), axis=0, return_inverse=True); weld = weld.ravel()
    lt = np.empty(len(me.polygons), 'i4'); me.polygons.foreach_get('loop_total', lt); vi = np.empty(len(me.loops), 'i4'); me.loops.foreach_get('vertex_index', vi); v = weld[vi]; f = np.repeat(np.arange(len(lt)), lt); h = h.astype(bool)
    for _ in range(rings): seen = np.zeros(weld.max() + 1, bool); seen[v[~h[f]]] = True; h = h & ~(np.bincount(f, seen[v], len(lt)) > 0)
    return h.astype('i4')
def hide(me):
    """Грані, яких не видно з жодної точки огляду (спід ковдри, боки книжок): у світлі їм майже не дають місця, а з файлу викидають."""
    global TREE
    dg = bpy.context.evaluated_depsgraph_get()
    if not TREE:
        V, F = [], []
        for o in scene.objects:
            if o.type != 'MESH' or 'group' not in o or o['group'] == 'soon' or o['group'] == 'goods': continue
            k = len(V); M = o.matrix_world; V += [M @ v.co for v in o.data.vertices]; F += [[k + i for i in p.vertices] for p in o.data.polygons]
        TREE = BVHTree.FromPolygons(V, F)
    r = np.random.default_rng(3); eyes = [C @ Vector((float(r.uniform(-17, 17)), float(r.uniform(3, 24)), z)) for z in (60, 14, 32, 5, 22, 45, 9, 38) for _ in range(8)]; h = np.zeros(len(me.polygons), 'i4')
    for p in me.polygons:
        if p.area > 5: continue
        c = p.center; P = [c] + [c.lerp(me.vertices[i].co, .93) for i in p.vertices[:8 if p.area > .3 else 1]]; hid = True
        for e in eyes:
            for q in P:
                d = e - q; L = d.length; d /= L
                if TREE.ray_cast(q + d * .012, d, L)[0] is None: hid = False; break
            if not hid: break
        h[p.index] = hid
    h = shy(me, h); me.attributes.new('hid', 'INT', 'FACE').data.foreach_set('value', h); dn = np.empty(len(h), 'f4'); me.attributes['dense'].data.foreach_get('value', dn); me.attributes['dense'].data.foreach_set('value', dn * np.where(h, .12, 1)); print('HID', me.name, h.sum(), 'з', len(h), flush=True)
def joined(a, b, n):                                                    # номер зв'язаної частини для кожної з n точок
    p = np.arange(n)
    while True:
        m = np.minimum(p[a], p[b]); q = p.copy(); np.minimum.at(q, a, m); np.minimum.at(q, b, m); np.minimum.at(q, p[a], m); np.minimum.at(q, p[b], m); q = q[q]
        if (q == p).all(): return p
        p = q
def welded(me):
    co = np.empty(len(me.vertices) * 3, 'f4'); me.vertices.foreach_get('co', co); _, weld = np.unique(np.round(co.reshape(-1, 3) / 1e-3).astype('i8'), axis=0, return_inverse=True)
    lt = np.empty(len(me.polygons), 'i4'); me.polygons.foreach_get('loop_total', lt); vi = np.empty(len(me.loops), 'i4'); me.loops.foreach_get('vertex_index', vi); f = np.repeat(np.arange(len(lt)), lt); ls = np.concatenate([[0], np.cumsum(lt)[:-1]]); return weld.ravel()[vi], f, ls, lt
def islands(v, uv, f, ls, nf):                                          # острівець розгортки кожної грані й уся річ, до якої вона належить
    _, key = np.unique(np.column_stack([v, np.round(uv * 1e5).astype('i8')]), axis=0, return_inverse=True); key = key.ravel()
    return joined(key, key[ls[f]], key.max() + 1)[key[ls]], joined(v, v[ls[f]], v.max() + 1)[v[ls]]
def uvarea(uv, f, ls, lt):
    nx = np.arange(len(uv)) + 1; end = ls + lt - 1; nx[end] = ls; d = uv - uv[ls][f]; e = d[nx]; return np.abs(np.bincount(f, d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0], len(ls))) / 2
def adopt(me, lost, uv, a):
    """Дрібні й темні клаптики беруть світло із сусідньої великої грані: інакше на тканині лишаються крапки. З кількох сусідів — найсвітліша: у фаски спід завжди чорний."""
    v, f, ls, lt = welded(me); n = v.max() + 1; got = np.zeros(n, bool); at = np.zeros((n, 2), 'f4'); mid = np.column_stack([np.bincount(f, uv[:, i], len(ls)) for i in (0, 1)]) / lt[:, None]
    k = a.shape[0]; lum = np.zeros(n); near = uv * .85 + mid[f] * .15; x, y = (near * k).astype(int).clip(0, k - 1).T; b = a.sum(2)[y, x]
    i = np.flatnonzero(~lost[f]); i = i[np.argsort(b[i], kind='stable')]; at[v[i]] = near[i]; lum[v[i]] = b[i]; got[v[i]] = True; left = lost.copy()
    for _ in range(300):
        c = left & (np.bincount(f, got[v], len(ls)) > 0)
        if not c.any(): break
        first = np.full(len(ls), -1); i = np.flatnonzero(got[v]); i = i[np.argsort(lum[v[i]], kind='stable')]; first[f[i]] = i; uv[c[f]] = at[v[first[f[c[f]]]]]; left &= ~c
        j = np.flatnonzero(c[f] & ~got[v]); at[v[j]] = uv[j]; lum[v[j]] = lum[v[first[f[j]]]]; got[v[j]] = True
    return uv, left
def unwrap(o, g):
    """Розгортка для світла: рахуємо на зшитій копії (у gltf вершини розрізані по швах), щоб острівців було мало."""
    me = o.data
    if g in ('shell', 'desk', 'props'): hide(me)
    if g in ('floor', 'shell'):                                                  # далекий бік кімнати дрібніший
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=C @ Vector((0, 0, 20)), plane_no=C.to_3x3() @ Vector((0, 0, 1))); d = bm.faces.layers.float['dense']
        for f in bm.faces: c = CI @ f.calc_center_median(); f[d] = (.45 if c.z > 20 else 1.) * (1. if g == 'floor' else 1.8 if c.z < -7.9 else .8)
        bm.to_mesh(me); bm.free()
    me.attributes.new('fid', 'INT', 'FACE').data.foreach_set('value', np.arange(len(me.polygons), dtype='i4')); w = me.copy(); bm = bmesh.new(); bm.from_mesh(w); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=3e-4); bm.to_mesh(w); bm.free(); w.materials.clear(); q = bpy.data.objects.new('w', w); scene.collection.objects.link(q)
    bpy.ops.object.select_all(action='DESELECT'); q.select_set(True); bpy.context.view_layer.objects.active = q; w.uv_layers.active = w.uv_layers['UV1']
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.smart_project(angle_limit=math.radians(70), island_margin=0, scale_to_bounds=False); bpy.ops.object.mode_set(mode='OBJECT')
    ls = np.empty(len(w.polygons), 'i4'); w.polygons.foreach_get('loop_total', ls); dn = np.empty(len(w.polygons), 'f4'); w.attributes['dense'].data.foreach_get('value', dn); uv = np.empty(len(w.loops) * 2, 'f4'); w.uv_layers['UV1'].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2) * np.repeat(dn, ls)[:, None]; w.uv_layers['UV1'].data.foreach_set('uv', uv.ravel())
    v, f, st, lt = welded(w); uv = uv.astype('f4'); isl, whole = islands(v, uv, f, st, len(lt)); ar = uvarea(uv, f, st, lt); px = np.bincount(isl, ar, len(v))[isl] / ar.sum() * 2048 ** 2 * .55; tiny = (px < 60) & (g != 'goods')
    hid = np.zeros(len(lt), 'i4')
    if 'hid' in w.attributes: w.attributes['hid'].data.foreach_get('value', hid)
    gone = tiny | (hid > 0); alone = np.ones(len(v), bool); alone[whole[~gone]] = False; gone &= ~alone[whole] | (hid > 0); print('ISLANDS', g, len(np.unique(isl)), '->', len(np.unique(isl[~gone])), 'граней без власного місця', gone.sum(), 'з', len(gone), flush=True)
    bm = bmesh.new(); bm.from_mesh(w); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.flatnonzero(gone)], context='FACES'); bm.to_mesh(w); bm.free(); ls = np.empty(len(w.polygons), 'i4'); w.polygons.foreach_get('loop_total', ls)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=.0016, shape_method='CONVEX' if len(w.polygons) < 30000 else 'AABB'); bpy.ops.object.mode_set(mode='OBJECT')
    fid = np.empty(len(w.polygons), 'i4'); w.attributes['fid'].data.foreach_get('value', fid); uv = np.empty(len(w.loops) * 2, 'f4'); w.uv_layers['UV1'].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    def corner(m): v = np.empty(len(m.vertices) * 3, 'f4'); m.vertices.foreach_get('co', v); i = np.empty(len(m.loops), 'i4'); m.loops.foreach_get('vertex_index', i); s = np.empty(len(m.polygons), 'i4'); m.polygons.foreach_get('loop_start', s); return v.reshape(-1, 3)[i], s
    pw, sw = corner(w); po, so = corner(me); lt = np.empty(len(me.polygons), 'i4'); me.polygons.foreach_get('loop_total', lt); res = np.zeros((len(me.loops), 2), 'f4'); lost = np.ones(len(me.polygons), bool); lost[fid] = False
    for f, s, n in zip(fid, sw, ls):
        A = pw[s:s + n]; o0 = so[f]; B = po[o0:o0 + lt[f]]; res[o0:o0 + lt[f]] = uv[s + ((B[:, None] - A[None]) ** 2).sum(2).argmin(1)]
    res[np.repeat(lost, lt)] = -9                                       # поза картинкою: інакше ці грані ставили б темні крапки на сусідів
    me.attributes.new('lost', 'INT', 'FACE').data.foreach_set('value', lost.astype('i4')); me.uv_layers['UV1'].data.foreach_set('uv', res.ravel()); me.attributes.remove(me.attributes['fid']); bpy.data.objects.remove(q); o.select_set(True); bpy.context.view_layer.objects.active = o; me.uv_layers.active = me.uv_layers['UV1']
def calm(a, ok):
    """Вузькі острівці (рейки, ніжки, ребра) денойзер не розгладжує: усереднюємо світло в межах самого острівця."""
    d = cv2.distanceTransform(ok.astype('u1'), cv2.DIST_L2, 5); c, lab = cv2.connectedComponents(ok.astype('u1'), connectivity=4); big = np.zeros(c, 'f4'); np.maximum.at(big, lab.ravel(), d.ravel()); half = big[lab]
    w = ok.astype('f4'); out = np.where(ok[..., None], a, 0).astype('f4')
    for step, most in ((0, 30), (1, 30), (2, 14), (3, 14), (4, 14), (5, 14), (6, 7), (7, 7), (8, 7), (9, 7), (10, 7), (11, 7)):
        b = cv2.blur(out * w[..., None], (3, 3)) / np.maximum(cv2.blur(w, (3, 3)), 1e-6)[..., None]; out = np.where((ok & (half < most))[..., None], b, out)
    return out
def stitch(me, a, uv):
    """Шви світла: в одній точці гладкої поверхні різні клаптики розгортки мають світити однаково."""
    n = a.shape[0]; v, f, ls, lt = welded(me); mid = np.column_stack([np.bincount(f, uv[:, i], len(ls)) for i in (0, 1)]) / lt[:, None]; near = ((uv * .8 + mid[f] * .2) * n - .5).astype('f4')
    val = cv2.remap(a, near[None, :, 0].reshape(-1, 1).copy(), near[None, :, 1].reshape(-1, 1).copy(), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[:, 0] if len(near) < 32000 else np.concatenate([cv2.remap(a, near[i:i + 32000, 0].reshape(-1, 1).copy(), near[i:i + 32000, 1].reshape(-1, 1).copy(), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[:, 0] for i in range(0, len(near), 32000)])
    nr = np.empty(len(me.loops) * 3, 'f4'); me.corner_normals.foreach_get('vector', nr); nr = np.round(nr.reshape(-1, 3) * 5).astype('i8'); _, key = np.unique(np.column_stack([v, nr]), axis=0, return_inverse=True); key = key.ravel()
    ar = np.empty(len(ls), 'f4'); me.polygons.foreach_get('area', ar); w = (ar[f] + 1e-7) * (uv[:, 0] > -1); tot = np.bincount(key, w); mean = np.column_stack([np.bincount(key, w * val[:, i]) for i in range(3)]) / np.maximum(tot, 1e-12)[:, None]
    r = np.clip((mean[key] + .02) / (val + .02), .45, 2.2).astype('f4'); r[ar[f] > .12] = 1                                   # великі грані — еталон, до них підтягуються дрібні
    me.calc_loop_triangles(); T = np.empty(len(me.loop_triangles) * 3, 'i4'); me.loop_triangles.foreach_get('loops', T); T = T.reshape(-1, 3); P = uv[T] * n - .5; x0 = np.floor(P.min(1)).astype(int); x1 = np.ceil(P.max(1)).astype(int); d = (x1 - x0).max(1) + 1
    A, B, D = P[:, 0], P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]; det = B[:, 0] * D[:, 1] - B[:, 1] * D[:, 0]; ok = (np.abs(det) > 1e-6) & (x0.min(1) >= -1) & (x1.max(1) <= n); out = np.zeros((n, n, 3), 'f4'); wt = np.zeros((n, n), 'f4')
    for lo, hi in ((0, 4), (4, 8), (8, 16), (16, 32), (32, 64), (64, 128), (128, 4096)):
        I = np.flatnonzero(ok & (d > lo) & (d <= hi)); m = min(hi, int(d[I].max()) if len(I) else 1); gy, gx = np.mgrid[0:m, 0:m]; gx, gy = gx.ravel(), gy.ravel(); step = max(1, 4000000 // len(gx))
        for k in range(0, len(I), step):
            J = I[k:k + step]; X = x0[J, 0][:, None] + gx; Y = x0[J, 1][:, None] + gy; qx, qy = X - A[J, 0][:, None], Y - A[J, 1][:, None]; b = (qx * D[J, 1][:, None] - qy * D[J, 0][:, None]) / det[J][:, None]; c = (B[J, 0][:, None] * qy - B[J, 1][:, None] * qx) / det[J][:, None]
            pad = (.75 * np.maximum(np.linalg.norm(B[J], axis=1), np.linalg.norm(D[J], axis=1)) / np.abs(det[J]))[:, None].clip(0, .6); hit = (b > -pad) & (c > -pad) & (b + c < 1 + pad) & (X >= 0) & (Y >= 0) & (X < n) & (Y < n); ii, jj = np.nonzero(hit); bb, cc = b[ii, jj].clip(0, 1), c[ii, jj].clip(0, 1); q = np.maximum(bb + cc, 1); bb, cc = bb / q, cc / q
            inside = (b[ii, jj] >= 0) & (c[ii, jj] >= 0) & (b[ii, jj] + c[ii, jj] <= 1); u = np.where(inside, 1., 1e-3).astype('f4'); R = r[T[J]][ii]; R = R[:, 0] * (1 - bb - cc)[:, None] + R[:, 1] * bb[:, None] + R[:, 2] * cc[:, None]; p = Y[ii, jj] * n + X[ii, jj]
            for ch in range(3): out[..., ch] += np.bincount(p, R[:, ch] * u, n * n).reshape(n, n)
            wt += np.bincount(p, u, n * n).reshape(n, n)
    hit = wt > 0; return fill(np.where(hit[..., None], a * out / np.maximum(wt, 1e-9)[..., None], a).astype('f4'), ~hit)
done = {}
for g in ('floor', 'shell', 'desk', 'props', 'goods', 'soon'):
    objs = groups[g]; bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        if o.data.users > 1: o.data = o.data.copy()
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.join(); o = done[g] = bpy.context.object; o.name = g; me = o.data; me.uv_layers.active = me.uv_layers['UV1']
    unwrap(o, g)
    uv = np.empty(len(me.loops) * 2, 'f4'); me.uv_layers['UV1'].data.foreach_get('uv', uv); bm = bmesh.new(); bm.from_mesh(me); L = bm.loops.layers.uv['UV1']; ar = sum(abs(sum((f.loops[i][L].uv.cross(f.loops[(i + 1) % len(f.loops)][L].uv)) for i in range(len(f.loops))) / 2) for f in bm.faces); a3 = sum(f.calc_area() for f in bm.faces); bm.free(); print('UV', g, 'площа', round(ar, 3), 'px/од', round(SIZE[g] * math.sqrt(ar / a3), 1), flush=True)
    if os.environ.get('UVONLY'): continue
    t0 = time.time(); n = SIZE[g]; keep = f'{OUT}/raw-{g}.npy'; again = bool(os.environ.get('AGAIN')) and os.path.exists(keep)     # AGAIN=1 — лише обробка вже порахованого
    img = bpy.data.images.new(g, n, n, float_buffer=True, alpha=False)
    for m in {m for m in me.materials if m}: nd = m.node_tree.nodes.new('ShaderNodeTexImage'); nd.name = 'BAKE'; nd.image = img; m.node_tree.nodes.active = nd
    me.uv_layers['UV1'].active_render = True; img.pixels.foreach_set(np.full(n * n * 4, -1, 'f4')); img.update(); again or bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=0, use_clear=False); raw = np.load(keep).astype('f4') if again else np.array(img.pixels[:], 'f4').reshape(n, n, 4)[..., :3]; me.uv_layers['UV0'].active_render = True; again or np.save(keep, raw.astype('f2'))
    for m in {m for m in me.materials if m}: m.node_tree.nodes.remove(m.node_tree.nodes['BAKE'])
    empty = raw[..., 0] < 0; hole = raw.sum(2) < 2e-3                    # порожнє й сховане під іншими речами
    med = np.dstack([cv2.medianBlur(fill(raw, hole)[..., i], 5) for i in range(3)]); la, lm = raw.sum(2), med.sum(2); odd = ~hole & ((la > 3 * lm + .05) | (la < lm / 3)); raw = np.where(odd[..., None], med, raw)
    a = denoise(g, fill(raw, hole)); a = calm(np.where(hole[..., None], raw, a), ~hole)
    v, f, ls, lt = welded(me); uv = uv.reshape(-1, 2); isl, _ = islands(v, uv, f, ls, len(lt)); mid = np.column_stack([np.bincount(f, uv[:, i], len(lt)) for i in (0, 1)]) / lt[:, None]; P = np.concatenate([mid[f] * .5 + uv * .5, mid]) * n; F = np.concatenate([f, np.arange(len(lt))]); x, y = P.astype(int).clip(0, n - 1).T
    good = np.bincount(isl[F], ~hole[y, x], len(v)) / np.maximum(np.bincount(isl[F], minlength=len(v)), 1); big = uvarea(uv, f, ls, lt); dark = (good < .3)[isl] & (big > 0) & (np.bincount(isl, big, len(v))[isl] * 2048 ** 2 < 500) & (g in ('desk', 'props')); lost = np.zeros(len(lt), 'i4'); me.attributes['lost'].data.foreach_get('value', lost); me.attributes.remove(me.attributes['lost']); a = fill(a, hole)
    if g not in ('floor', 'shell'): t1 = time.time(); a = stitch(me, a, uv); a = stitch(me, a, uv); print('STITCH', g, round(time.time() - t1), 'с', flush=True)
    uv, left = adopt(me, dark | (lost > 0), uv, a); me.uv_layers['UV1'].data.foreach_set('uv', uv.ravel()); print('DARK', g, dark.sum(), 'лишилось', left.sum(), flush=True)
    print('BAKED', g, round(time.time() - t0), 'с', len(me.polygons), 'заповнено', round(1 - hole.mean(), 2), 'p50/99/max', np.percentile(a, [50, 99, 100]).round(2), flush=True)
    e = np.clip(a[::-1] / RANGE, 0, 1); e = np.where(e <= .0031308, e * 12.92, 1.055 * np.maximum(e, 1e-9) ** (1 / 2.4) - .055); cv2.imwrite(f'{OUT}/light-{g}.png', (e[..., ::-1] * 255 + np.random.default_rng(1).uniform(0, 1, (n, n, 1))).clip(0, 255).astype('u1'))
if os.environ.get('UVONLY'): sys.exit()
for m in bpy.data.materials:                                          # повертаємо метал і нормалі
    if 'cut' not in m: continue
    t = m.node_tree; b = t.nodes['Principled BSDF']; b.inputs['Metallic'].default_value = m['metal']; b.inputs['Transmission Weight'].default_value = m['trans']
    for a, s, i in json.loads(m['cut']):
        if i != 'Alpha': t.links.new(t.nodes[a].outputs[s], b.inputs[i])
out = [done[g] for g in ('floor', 'shell', 'desk', 'props')]
for g in ('goods', 'soon'):                                           # кожна річ — окремий вузол у власних осях
    src = done[g]
    for i, name in enumerate(names):
        ids = np.empty(len(src.data.polygons), 'i4'); src.data.attributes['gid'].data.foreach_get('value', ids)
        if not i or not (ids == i).any(): continue
        bm = bmesh.new(); bm.from_mesh(src.data); lay = bm.faces.layers.int['gid']; bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[lay] != i], context='FACES'); used = sorted({f.material_index for f in bm.faces})
        for f in bm.faces: f.material_index = used.index(f.material_index)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for j in used: me.materials.append(src.data.materials[j])
        M = C @ Matrix(INFO['things'][name]) @ CI; me.transform(M.inverted()); o = bpy.data.objects.new(name, me); scene.collection.objects.link(o); o.matrix_world = M; out.append(o)
for o in out[1:4]:
    bm = bmesh.new(); bm.from_mesh(o.data); d = bm.faces.layers.int['hid']; bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[d]], context='FACES'); bm.to_mesh(o.data); bm.free()
bm = bmesh.new(); lay = bm.loops.layers.uv.new('UV0')
for g in INFO['glass']:
    for l, u in zip(bm.faces.new([bm.verts.new(C @ Vector(p)) for p in g]).loops, ((0, 0), (1, 0), (1, 1), (0, 1))): l[lay].uv = u
me = bpy.data.meshes.new('sky'); bm.to_mesh(me); bm.free(); m = bpy.data.materials.new('sky'); m.use_nodes = True; nd = m.node_tree.nodes.new('ShaderNodeTexImage'); nd.image = bpy.data.images.load(os.path.abspath(OUT + '/../tex/sky.png')); m.node_tree.links.new(nd.outputs[0], m.node_tree.nodes['Principled BSDF'].inputs['Base Color']); me.materials.append(m); o = bpy.data.objects.new('sky', me); scene.collection.objects.link(o); out.append(o)
bpy.ops.object.select_all(action='DESELECT')
for o in out:
    o.select_set(True)
    for a in ('gid', 'dense', 'hid'):
        if a in o.data.attributes: o.data.attributes.remove(o.data.attributes[a])
bpy.ops.export_scene.gltf(filepath=f'{OUT}/room_raw.glb', use_selection=True, export_normals=True, export_yup=True, export_extras=False, export_apply=False); print('EXPORT', os.path.getsize(f'{OUT}/room_raw.glb') // 1024, flush=True)
