"""Мансарда школяра: геометрія, світло, запікання (pip install bpy==4.5.18 numpy opencv-python-headless).
python room.py МОДЕЛІ_POLYHAVEN ТЕКСТУРИ ТОВАРИ КУДИ → КУДИ/room.blend; далі view.py або bake.py"""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import kit; from kit import *
import cv2
kit.PH, kit.TEX, GOODS, OUT = sys.argv[1:5]; os.makedirs(OUT, exist_ok=True); random.seed(7); rnd = random.Random(7); np.random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
import soon
W, K, R, Z0, Z1 = 22., 14., 33., -8., 40.                              # півширина, низька стіна, гребінь, задня стіна, передня
SL = math.atan2(R - K, W); on = lambda u, z, d=0, s=1: Vector((s * (W - u * math.cos(SL) - d * math.sin(SL)), K + u * math.sin(SL) - d * math.cos(SL), z)); LEN = W / math.cos(SL)
OAK = mat('oak', tex='oak', size=6.5, rough=.48, bump=.6); OAKD = mat('oakd', '#a2805c', 'oak', 6.5, .5, .6); PAINT = mat('paint', '#f4efe6', rough=.42); WALL = mat('wall', '#f5ead9', 'plaster', 16, .92, .5); BEAD = mat('bead', '#9fb0c8', 'bead', 7.2, .5); BOARD = mat('board', '#f6ecdd', 'board', 7.6, .55); FLOOR = mat('floor', None, 'floor', 15, .4, .5)
BRASS = mat('brass', '#c79a4b', rough=.28, metal=1); INK = mat('ink', '#2b3580', rough=.35); LINEN = mat('linen', '#efe6d8', 'linen', 5, .95); LINB = mat('linb', '#8fa3c4', 'linen', 5, .95); LINT = mat('lint', '#d9a441', 'linen', 5, .95); LINR = mat('linr', '#c9785a', 'linen', 5, .95); LINP = mat('linp', '#e7bfae', 'linen', 5, .95); KNIT = mat('knit', '#ead9bd', 'knit', 3.4, 1, 1.); WOOL = mat('wool', '#f0e6d6', 'wool', 3.2, 1); WOOLB = mat('woolb', '#7f8fb8', 'wool', 3.2, 1); VELV = mat('velv', '#c78f74', 'velvet', 5, .9); WICK = mat('wick', None, 'wicker', 4.2, .75); PAPER = mat('paper', '#f7f2e8', rough=.9); ROPE = mat('rope', '#cbb48c', 'wool', 1.5, .95); BLACK = mat('dark', '#3a3530', rough=.6)
pal = {k: mat('c_' + k, v, rough=.6) for k, v in dict(sage='#a3b59a', mustard='#dcae52', clay='#c97c5d', sky='#9db7d6', cream='#f0e4cf', rose='#e3b5a8', navy='#46558f', white='#f6f2ea').items()}
# ---------- стіни
At.group = 'shell'
bm = bmesh.new(); F = [(-W, 11.2), (W, 11.2), (W, K), (0, R), (-W, K)]; rc, rr = 26.3, 2.75
es = []
for ring in (F, [(rr * math.cos(a), rc + rr * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 65)[:-1]]): vs = [bm.verts.new((x, y, Z0)) for x, y in ring]; es += [bm.edges.new((vs[i - 1], vs[i])) for i in range(len(vs))]
bmesh.ops.triangle_fill(bm, use_beauty=True, edges=es)
for f in bm.faces:
    f.normal_update()
    if f.normal.z < 0: f.normal_flip()
add(bm, WALL, smooth=False, solid=False, grain=0)
def wall(m, a, b, c, d, grain=1, n=None):                             # чотирикутник: лицем у кімнату
    bm = bmesh.new(); f = bm.faces.new([bm.verts.new(p) for p in (a, b, c, d)]); f.normal_update(); mid = (Vector(a) + Vector(c)) / 2
    if f.normal.dot(Vector((0, 12, 12)) - mid) < 0: f.normal_flip()
    return add(bm, m, smooth=False, solid=False, grain=grain)
wall(BEAD, (-W, 0, Z0), (W, 0, Z0), (W, 11.2, Z0), (-W, 11.2, Z0), 0)
At.group = 'floor'; At.dense = 1.; wall(FLOOR, (-W, 0, Z0), (W, 0, Z0), (W, 0, Z1), (-W, 0, Z1), 0); At.group = 'shell'; At.dense = .8
for s in (-1, 1): wall(BEAD, (s * W, 0, Z0), (s * W, 0, Z1), (s * W, 11.2, Z1), (s * W, 11.2, Z0), 2); wall(WALL, (s * W, 11.2, Z0), (s * W, 11.2, Z1), (s * W, K, Z1), (s * W, K, Z0), 2)
SKY = [(-1, 7.5, 18.5, -3.2, 5.8), (-1, 7.5, 18.5, 13, 23), (1, 9, 18, 9, 18)]                                     # мансардні вікна: бік, u0, u1, z0, z1
def slope(s):
    holes = [h for h in SKY if h[0] == s]; us = sorted({0, LEN, *[u for h in holes for u in h[1:3]]}); zs = sorted({Z0, Z1, *[z for h in holes for z in h[3:5]]}); bm = bmesh.new(); lay = bm.loops.layers.uv.new('UV0')
    for u0, u1 in zip(us, us[1:]):
        for z0, z1 in zip(zs, zs[1:]):
            if any(h[1] <= u0 < h[2] and h[3] <= z0 < h[4] for h in holes): continue
            f = bm.faces.new([bm.verts.new(on(u, z, 0, s)) for u, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))])
            for l, (u, z) in zip(f.loops, ((u0, z0), (u1, z0), (u1, z1), (u0, z1))): l[lay].uv = (u / 7.6, z / 7.6)
            f.normal_update()
            if f.normal.y > 0: f.normal_flip()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4); add(bm, BOARD, smooth=False, solid=False, uv=False)
slope(-1); slope(1); At.dense = 1.
At.group = 'trim'; At.dense = .55
def slab(m, s, u0, u1, z0, z1, d0, d1, bevel=.06, grain=0):            # брус, що лежить на схилі
    c = on((u0 + u1) / 2, (z0 + z1) / 2, (d0 + d1) / 2, s); a = math.degrees(SL); box(m, c, (u1 - u0, abs(d1 - d0), z1 - z0), bevel, rz=-a if s > 0 else a, grain=grain)
GLASS = []
for s, u0, u1, z0, z1 in SKY:                                          # глибокий відкіс, рама, перетинка
    for a, b, c, d in ((u0 - .35, u0, z0 - .35, z1 + .35), (u1, u1 + .35, z0 - .35, z1 + .35), (u0, u1, z0 - .35, z0), (u0, u1, z1, z1 + .35)): slab(PAINT, s, a, b, c, d, -2.2, .18, .05)
    for a, b, c, d in ((u0, u0 + .5, z0, z1), (u1 - .5, u1, z0, z1), (u0, u1, z0, z0 + .5), (u0, u1, z1 - .5, z1)): slab(OAK, s, a, b, c, d, -1.7, -1.1, .05)
    GLASS.append([on(u, z, -1.6, s) for u, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))])
for z in (-7.55, 8.6, 25.6):                                           # крокви й гребінь
    for s in (-1, 1): slab(OAKD, s, 0, LEN - .4, z - .45, z + .45, .02, 1.0, .08)
box(OAKD, (0, R - 1.25, (Z0 + Z1) / 2), (1.1, 1.5, Z1 - Z0), .08, grain=2)
At.dense = 1.3
for s in (-1, 1): box(PAINT, (s * (W - .12), 11.25, (Z0 + Z1) / 2), (.34, .26, Z1 - Z0), .06); box(PAINT, (s * (W - .1), .6, (Z0 + Z1) / 2), (.22, 1.2, Z1 - Z0), .06)
box(PAINT, (0, 11.25, Z0 + .14), (2 * W, .26, .36), .06); box(PAINT, (0, .6, Z0 + .1), (2 * W, 1.2, .22), .06)
lathe(PAINT, [(rr - .02, -.9), (rr - .02, .1), (rr + .08, .2), (rr + .5, .2), (rr + .58, .1), (rr + .58, 0), (rr + .4, 0)][::-1], T((0, rc, Z0), 0, 90), 72, False, 40); [box(PAINT, (0, rc, Z0 - .55), z, .04) for z in ((.2, 2 * rr, .22), (2 * rr, .2, .22))]
GLASS.append([(-rr - .4, rc - rr - .4, Z0 - .8), (rr + .4, rc - rr - .4, Z0 - .8), (rr + .4, rc + rr + .4, Z0 - .8), (-rr - .4, rc + rr + .4, Z0 - .8)])
# ---------- парта
At.group = 'desk'; At.dense = 2.2
box(OAK, (0, 7.02, -4.5), (14.8, .36, 6.6), .12, grain=0); At.dense = 1.
box(OAK, (0, 6.45, -1.75), (13.3, .8, .22), .05); box(OAK, (0, 6.45, -7.2), (13.3, .8, .22), .05); [box(OAK, (s * 6.75, 6.45, -4.5), (.22, .8, 5.4), .05) for s in (-1, 1)]
for x in (-3.4, 3.4): box(OAK, (x, 6.42, -1.62), (6.0, .7, .12), .05); lathe(BRASS, [(.0001, 0), (.1, 0), (.08, .1), (.17, .2), (.19, .27), (.14, .33), (.0001, .35)], T((x, 6.42, -1.56), 0, 90), 24)
for x in (-6.75, 6.75):
    for z in (-7.2, -1.8): rod(OAK, (x, 6.9, z), (x * 1.03, 0, z + (.18 if z > -4 else -.1)), .33, .19, 24)
At.dense = 1.7; box(OAK, (0, 12.84, -6.85), (14.6, .28, 2.3), .08); box(OAK, (0, 17.64, -6.95), (10.4, .28, 2.1), .08); At.dense = 1.
for y, xs in ((12.7, (-5.9, 5.9)), (17.5, (-3.9, 3.9))):
    for x in xs: box(BRASS, (x, y - .62, Z0 + .06), (.24, 1.3, .1), .03); box(BRASS, (x, y - .06, -7.0), (.24, .1, 1.9), .03); tube(BRASS, [(x, y - 1.05, Z0 + .1), (x, y - .75, -7.4), (x, y - .3, -6.7), (x, y - .1, -6.4)], .06, 8)
# планка з кілочками
for x0, x1, xs in ((-15.2, -7.5, (-14.2, -12.2, -9.05, -8.0)), ): 
    box(OAK, ((x0 + x1) / 2, 13.35, Z0 + .13), (x1 - x0, 1.0, .24), .07); [rod(OAK, (x, 13.3, Z0 + .2), (x, 13.42, Z0 + .95), .11, .1) for x in xs]; [ball(OAK, (x, 13.43, Z0 + .98), .15, n=16) for x in xs]
# лампа
Lp = Vector((-6.2, 7.2, -5.6)); lathe(INK, [(.0001, 0), (.82, 0), (.86, .04), (.86, .13), (.8, .19), (.14, .24), (.1, .42), (.0001, .42)], T(Lp), 48); J1 = Lp + Vector((-.55, 3.1, -.35)); J2 = Lp + Vector((.95, 4.7, .1)); rod(BRASS, Lp + Vector((0, .3, 0)), J1, .06); rod(BRASS, J1, J2, .06); ball(INK, J1, .15, n=18); ball(INK, J2, .13, n=18)
HD = T(J2, 0, 0, 34); lathe(INK, [(.0001, .42), (.16, .42), (.2, .38), (.24, .12), (.42, -.12), (.78, -.62), (.82, -.74), (.79, -.74), (.74, -.62), (.38, -.1), (.2, .06), (.0001, .06)], HD, 56); BULB = mat('bulb', '#fff2d8', emit=('#ffd9a0', 9.)); ball(BULB, (0, -.32, 0), .24, HD, 20)
# рослина й книжки на верхній полиці
model('plant.table', (4.4, 17.78, -7.0), 20, 9)
def books(x, y, z, hs, ws, ds, cols, M=Matrix(), lean=0):
    for h, w, d, c in zip(hs, ws, ds, cols): q = M @ T((x + w / 2, y, z), 0, 0, lean); box(pal[c], q @ Vector((0, h / 2, 0)), (w, h, d), .035, rz=lean) if M == Matrix() else None; box(PAPER, q @ Vector((0, h / 2 + .012, -.02)), (w - .1, h - .06, d - .03), .01, rz=lean); [box(pal['cream'], q @ Vector((0, h * t, d / 2 + .004)), (w * .72, .05, .012), 0, rz=lean) for t in (.2, .8)]; x += w + .02
    return x
books(-4.95, 17.78, -7.0, (2.1, 1.9, 2.2), (.32, .24, .36), (1.5, 1.4, 1.55), ('navy', 'mustard', 'sage'))
# ---------- стілець з рюкзаком
At.group = 'props'; At.dense = 1.; S0 = T((-10.2, 0, .6), 14); At.M = S0
At.dense = 1.4; prism(OAK, rrect(4.5, 4.3, .7), .34, T((0, 4.16, 0)), .1, grain=0); At.dense = 1.
for x, z in ((-1.75, 1.7), (1.75, 1.7), (-1.6, -1.7), (1.6, -1.7)): rod(OAK, (x, 4.2, z), (x * 1.16, 0, z * 1.18), .25, .17)
for z in (1.0,): rod(OAK, (-1.95, 1.7, 1.85), (-1.83, 1.7, -1.85), .1); rod(OAK, (1.95, 1.7, 1.85), (1.83, 1.7, -1.85), .1); rod(OAK, (-1.9, 1.7, 0), (1.9, 1.7, 0), .1)
for x in np.linspace(-1.75, 1.75, 6): rod(OAK, (x, 4.4, -1.8), (x * 1.08, 8.5, -2.5 + .25 * (x / 1.8) ** 2), .115, .1)
sheet(OAK, [[(x, 8.35 + v, -2.68 + .28 * (x / 2.2) ** 2 + .3 * w) for x in np.linspace(-2.25, 2.25, 24)] for v, w in ((0, 0), (.1, -.02), (.75, -.06), (.85, -.05), (.85, 1), (.75, 1.05), (.1, 1.02), (0, 1), (0, 0))[::-1]]); At.M = Matrix()
# ---------- табурет з обідом
At.dense = 1.5; lathe(OAK, [(.0001, 3.98), (2.3, 3.98), (2.42, 4.06), (2.42, 4.24), (2.32, 4.32), (.0001, 4.32)], T((-8.9, 0, 6.6)), 72); At.dense = 1.
for a in (30, 150, 270): rod(OAK, (-8.9 + 1.4 * math.sin(rad(a)), 4.1, 6.6 + 1.4 * math.cos(rad(a))), (-8.9 + 2.1 * math.sin(rad(a)), 0, 6.6 + 2.1 * math.cos(rad(a))), .24, .16)
# ---------- столик для творчості й пуфи
At.dense = 2.; prism(OAK, rrect(11.2, 7.4, 1.1), .34, T((4.4, 4.26, 10.5)), .1, grain=0); At.dense = 1.
for x in (0., 8.8):
    for z in (8.0, 13.0): rod(OAK, (x, 4.3, z), (x + (.35 if x > 4 else -.35), 0, z + (.3 if z > 10 else -.3)), .32, .2, 24)
def pouf(m, x, z, r=2.0, h=3.1): lathe(m, [(.0001, 0), (r * .86, 0), (r * .97, .14), (r, .5), (r * 1.02, h * .5), (r, h - .5), (r * .95, h - .16), (r * .82, h), (r * .4, h + .06), (.0001, h + .02)], T((x, 0, z)), 64, angle=0); lathe(m, [(r * .955, h - .17), (r * .985, h - .13), (r * .98, h - .08), (r * .94, h - .1)], T((x, 0, z)), 64, False, 0); ball(m, (x, h + .03, z), (.16, .07, .16), n=16)
pouf(VELV, -4.2, 13.4, 1.9, 2.9); pouf(mat('pouf', '#8fa3c4', 'linen', 5, .95), 13.4, 12.6)
# ---------- килим
At.group = 'floor'; At.dense = 1.3; RG = T((3.6, 0, 11.6)); lathe(WOOL, [(.0001, .16), (9.6, .16), (10.2, .15), (10.35, .08), (10.35, 0)], RG, 120); [lathe(WOOLB, [(b, .162), (b, .19), (a, .19), (a, .162)], RG, 120, False, 0) for a, b in ((8.9, 9.25), (8.3, 8.45))]; At.group = 'props'
# ---------- ліжко-кушетка вздовж лівої стіни
At.dense = 1.; bx, bz = -17.9, 3.4; BW, BL = 7.6, 20.5
for z in (bz - BL / 2, bz + BL / 2): box(OAK, (bx, 3.9 if z < bz else 3.2, z), (BW + .5, 6.0 if z < bz else 4.6, .42), .14, grain=0)
box(OAK, (bx + BW / 2 + .02, 2.1, bz), (.36, 1.7, BL), .1, grain=2); box(OAK, (bx, 1.5, bz), (BW, .3, BL - .4), .02); [box(OAK, (bx + sx * (BW / 2 - .1), .65, bz + sz * (BL / 2)), (.6, 1.3, .6), .1, grain=1) for sx in (-1, 1) for sz in (-1, 1)]
def soft(m, c, s, n=26, puff=.5, wr=.08, seed=0, M=Matrix()):            # м'яка подушка: опукла, зі складками до кутів
    q = np.random.default_rng(seed).normal(size=(4, 4)); P = []; bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2); bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=n, use_grid_fill=True); lay = bm.loops.layers.uv.new('UV0')
    for f in bm.faces:
        a = max(range(3), key=lambda i: abs(f.normal[i])); ax = [i for i in range(3) if i != a]
        for l in f.loops: l[lay].uv = [l.vert.co[i] * s[i] / 2 / m['size'] for i in ax]
    for v in bm.verts:
        x, y, z = v.co; r = max(abs(x), abs(z)); d = (1 - abs(x) ** 3.2) * (1 - abs(z) ** 3.2); e = max(0, d) ** puff; pinch = 1 - .07 * (1 - abs(x) ** 2) * abs(z) ** 6 - .0; px = x * (1 - .07 * (1 - z * z) * abs(x) ** 4); pz = z * (1 - .07 * (1 - x * x) * abs(z) ** 4)
        w_ = wr * (math.sin(5 * x + 3 * z + q[0, 0]) * .5 + math.sin(9 * z - 4 * x + q[0, 1]) * .35 + math.sin(13 * x * z + q[0, 2]) * .4) * (.3 + r); v.co = (px * s[0] / 2, (y * (.1 + .9 * e) * (1 + w_)) * s[1] / 2, pz * s[2] / 2)
    return add(bm, m, M @ T(c) if M == Matrix() else M, True, 0, uv=False)
soft(LINEN, (bx, 3.0, bz), (BW - .1, 2.3, BL - .6), 34, .16, .02, 1)                       # матрац
def drape(m, M, w, l, floor, n=70, seed=0, thick=.09, fold=1.):         # тканина, що впала на колайдери
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=n, y_segments=int(n * l / w), size=.5); bmesh.ops.scale(bm, vec=(w, l, 1), verts=bm.verts); lay = bm.loops.layers.uv.new('UV0'); r = np.random.default_rng(seed)
    for f in bm.faces:
        for lp in f.loops: lp[lay].uv = (lp.vert.co.x / m['size'], lp.vert.co.y / m['size'])
    for v in bm.verts: x, y = v.co.x / w, v.co.y / l; v.co.z = fold * (.35 * math.sin(x * 14 + seed + 2 * y) + .25 * math.sin(y * 17 + x * 6)); v.co.x *= 1 - .06 * fold
    me = bpy.data.meshes.new('d'); bm.to_mesh(me); bm.free(); o = bpy.data.objects.new('d', me); scene.collection.objects.link(o); me.transform(C @ M @ CI); me.materials.append(m); me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); c = o.modifiers.new('c', 'CLOTH').settings; c.quality = 8; c.mass = .5; c.bending_stiffness = .25; c.shrink_min = -.07; c.tension_stiffness = c.compression_stiffness = 12; o.modifiers['c'].collision_settings.collision_quality = 4; o.modifiers['c'].collision_settings.distance_min = .05; o.modifiers['c'].collision_settings.use_self_collision = True; o.modifiers['c'].collision_settings.self_distance_min = .06; return o
def settle(cloths, solids, frames=60, thick=.1):
    for s in solids: s.modifiers.new('k', 'COLLISION'); s.collision.thickness_outer = .06; s.collision.cloth_friction = 70
    scene.gravity = (0, 0, -60); scene.frame_end = frames
    for o in cloths: o.modifiers['c'].point_cache.frame_end = frames
    for f in range(1, frames + 1): scene.frame_set(f)
    for o in cloths: bake_mods(o); t = o.modifiers.new('s', 'SOLIDIFY'); t.thickness = thick; t.offset = 1; bake_mods(o); o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons)); keep(o)
    for s in solids: s.modifiers.clear()
bed = [o for o in OBJ if o['group'] == 'props'][-8:]
throw = drape(KNIT, T((bx + .7, 5.2, bz + 5.6), 4), 10.4, 6.4, 0, 64, 3, fold=.5); duvet = drape(LINB, T((bx + .35, 4.9, bz + 1.4)), 9.4, 15.0, 0, 84, 8, fold=.45)
settle([duvet], bed, 45, .32); settle([throw], [duvet, *bed], 45, .14)
PL = lambda x, y, z, ry, rx, rz=0: T((x, y, z), ry, rx, rz)
soft(LINEN, 0, (5.4, 2.0, 3.8), 22, .45, .09, 2, PL(bx - .2, 5.6, bz - 8.3, 0, 62)); soft(LINP, 0, (3.9, 1.7, 3.9), 22, .45, .1, 3, PL(bx + 1.5, 5.5, bz - 6.7, -14, 66)); soft(LINT, 0, (3.0, 1.4, 3.0), 20, .45, .1, 5, PL(bx - 1.6, 5.3, bz - 6.0, 16, 60)); soft(KNIT, 0, (4.2, 1.7, 4.2), 22, .45, .06, 6, PL(bx - 2.6, 5.7, bz - 1.0, 78, 64))
# ведмедик
At.dense = .8; B = T((bx + .9, 4.55, bz - 3.2), 42) @ Matrix.Scale(1.15, 4); FUR = mat('fur', '#c39a6b', 'wool', 1.6, 1); FURL = mat('furl', '#ead6b8', 'wool', 1.6, 1)
for c, r, m in (((0, .85, 0), (.78, .9, .66), FUR), ((0, .82, .3), (.5, .58, .42), FURL), ((0, 2.1, .06), (.68, .62, .6), FUR), ((0, 1.93, .52), (.3, .24, .26), FURL), ((.5, 2.62, 0), (.24, .24, .13), FUR), ((-.5, 2.62, 0), (.24, .24, .13), FUR), ((.5, 2.62, .08), (.14, .14, .08), FURL), ((-.5, 2.62, .08), (.14, .14, .08), FURL), ((.5, .25, .8), (.3, .3, .62), FUR), ((-.5, .25, .8), (.3, .3, .62), FUR), ((.5, .27, 1.36), (.2, .22, .08), FURL), ((-.5, .27, 1.36), (.2, .22, .08), FURL), ((0, 2.02, .77), (.09, .07, .05), BLACK), ((.24, 2.24, .55), .055, BLACK), ((-.24, 2.24, .55), .055, BLACK)): ball(m, c, r, B)
for s in (-1, 1): ball(FUR, (0, 0, 0), (.24, .58, .25), B @ T((s * .78, 1.0, .18), 0, -24, s * 26))
lathe(LINR, [(.6, 1.5), (.7, 1.52), (.72, 1.66), (.62, 1.7)], B, 40, False, 0); [prism(LINR, [(0, 0), (.5, .22), (.5, -.22)], .09, B @ T((0, 1.55, .64), a, 90), .03) for a in (0,)]; prism(LINR, [(0, 0), (-.5, .22), (-.5, -.22)], .09, B @ T((0, 1.55, .64), 0, 90), .03)
# ---------- стелаж праворуч
At.dense = 1.1; SX, SZ = 15.0, -6.2; SW, SH, SD = 11.0, 10.4, 3.4; cx = lambda i: SX - SW / 2 + .2 + (SW - .4) / 3 * (i + .5); cy = lambda j: .4 + (SH - .6) / 3 * j
for i in range(4): box(OAK, (SX - SW / 2 + (SW - .3) / 3 * i + .15, SH / 2 - .04, SZ), (.3, SH - .08, SD - .04), .05, grain=1)
for j in range(4): box(OAK, (SX, .25 + (SH - .4) / 3 * j, SZ), (SW - .02, .3, SD - .02), .05, grain=0)
box(PAINT, (SX, SH / 2, SZ - SD / 2 + .1), (SW - .1, SH - .2, .08), 0)
def basket(x, y, z, w, h, d, m=WICK):                                  # плетений кошик із вухами
    P = [];
    for t, k in ((0, .84), (.03, .9), (.5, .97), (1, 1), (1.03, .985), (1, .95), (.5, .92), (.08, .86)): P.append([(x + px * k, y + h * t, z - pz * k) for px, pz in rrect(w, d, .5, 5) + rrect(w, d, .5, 5)[:1]])
    sheet(m, P); prism(m, [(a * .86, b * .86) for a, b in rrect(w, d, .5, 5)], .05, T((x, y + .02, z)), 0); tube(m, [(x + a * 1.0, y + h * 1.0, z - b * 1.0) for a, b in rrect(w, d, .5, 5)], .1, 8, closed=True)
    for s in (-1, 1): tube(ROPE, [(x + s * w / 2 * 1.0, y + h * .8, z + .45), (x + s * (w / 2 + .22), y + h * 1.12, z + .3), (x + s * (w / 2 + .22), y + h * 1.12, z - .3), (x + s * w / 2, y + h * .8, z - .45)], .07, 8)
basket(cx(0), cy(0) + .02, SZ + .1, 3.0, 2.2, 2.9); basket(cx(2), cy(0) + .02, SZ + .1, 3.0, 2.2, 2.9)
soft(LINR, 0, (1.6, .9, 1.4), 12, .5, .1, 9, PL(cx(0) - .5, 2.55, SZ + .3, 20, 30)); ball(pal['sky'], (cx(2) + .5, 2.75, SZ + .2), .75); ball(pal['mustard'], (cx(2) - .65, 2.6, SZ + .5), .5)
cs = ['navy', 'cream', 'clay', 'sage', 'sky', 'mustard', 'rose', 'white']; rb = lambda n, y, x: books(x, y, SZ + .25, [rnd.uniform(1.75, 2.6) for _ in range(n)], [rnd.uniform(.2, .46) for _ in range(n)], [rnd.uniform(1.6, 2.1) for _ in range(n)], [cs[(k * 3 + n) % 8] for k in range(n)])
rb(8, cy(1) + .02, cx(0) - 1.6); rb(7, cy(2) + .02, cx(2) - 1.55); rb(5, cy(1) + .02, cx(2) - .1)
# райдуга-пазл
RB = T((cx(1), cy(1) + .02, SZ + .5)); 
for k, c in enumerate(('clay', 'mustard', 'cream', 'sage', 'sky')):
    r1, r0 = 1.45 - .25 * k, 1.45 - .25 * k - .23; prism(pal[c], [(r1 * math.cos(a), r1 * math.sin(a)) for a in np.linspace(0, math.pi, 25)] + [(r0 * math.cos(a), r0 * math.sin(a)) for a in np.linspace(math.pi, 0, 25)], .6, RB @ T((0, .32, .3), 0, 90), .04); [box(pal[c], RB @ Vector((s * (r1 + r0) / 2, .16, 0)), (.23, .33, .6), .03) for s in (-1, 1)]
# пірамідка з кілець
for k, c in enumerate(('clay', 'mustard', 'sage', 'sky', 'rose')): a, y = .98 - .15 * k, cy(0) + .14 + .37 * k; lathe(pal[c], [(.12, y), (a - .18, y)] + [(a - .18 + .18 * math.sin(math.radians(t)), y + .18 - .18 * math.cos(math.radians(t))) for t in range(20, 180, 20)] + [(a - .18, y + .36), (.12, y + .36)], T((cx(1) - .1, 0, SZ + .3)), 40)
lathe(OAK, [(.0001, cy(0) + .02), (1.0, cy(0) + .02), (1.02, cy(0) + .08), (1.0, cy(0) + .14), (.0001, cy(0) + .14)], T((cx(1) - .1, 0, SZ + .3)), 40); ball(pal['navy'], (cx(1) - .1, cy(0) + 2.2, SZ + .3), .24)
# кубики й машинка
for x, y, a, c, r in ((cx(1) - .7, cy(2) + .42, 8, 'clay', 0), (cx(1) + .25, cy(2) + .42, -12, 'cream', 0), (cx(1) - .25, cy(2) + 1.2, 20, 'sky', 0)): box(pal[c], (x, y, SZ + .5), (.78, .78, .78), .07, ry=a)
CR = T((cx(1) + 1.1, cy(2) + .02, SZ + 1.0), 30); box(OAK, CR @ Vector((0, .38, 0)), (.55, .34, 1.2), .12, ry=30); box(pal['clay'], CR @ Vector((0, .66, -.08)), (.48, .32, .6), .12, ry=30); [rod(pal['cream'], CR @ Vector((s * .24, .17, z)), CR @ Vector((s * .36, .17, z)), .17, n=20) for s in (-1, 1) for z in (-.36, .36)]
basket(cx(0), cy(2) + .02, SZ + .1, 2.9, 1.7, 2.7, WICK)
# на стелажі: глобус, рослина, картина
G = T((SX + 3.4, SH + .1, SZ)); lathe(OAK, [(.0001, 0), (.85, 0), (.85, .14), (.5, .22), (.12, .3), (.1, .75), (.0001, .75)], G, 40); tube(BRASS, [G @ Vector((0, 2.05 + 1.42 * math.sin(a), 0)) + Vector((1.42 * math.cos(a), 0, 0)) for a in np.linspace(-1.9, 1.35, 24)], .055, 8); ball(mat('globe', None, 'globe', 1, .35, 0), (0, 2.05, 0), 1.28, G, 40)
model('plant.floor-02', (SX - 3.7, SH + .05, SZ), 60, 5.6); model('plant.floor-tall', (19.0, 0, 1.4), 30, 8.3)
def frame(name, x, y, z, w, h, M=Matrix(), ry=0, rx=0):
    q = T((x, y, z), ry, rx); [box(OAK, q @ Vector(c), (s[0], s[1], s[2] - .02 * g), .04, ry=ry, rx=rx, grain=g) for c, s, g in (((0, h / 2 - .1, 0), (w, .2, .22), 0), ((0, -h / 2 + .1, 0), (w, .2, .22), 0), ((w / 2 - .1, 0, 0), (.2, h - .02, .22), 1), ((-w / 2 + .1, 0, 0), (.2, h - .02, .22), 1))]; bm = bmesh.new(); lay = bm.loops.layers.uv.new('UV0'); f = bm.faces.new([bm.verts.new((a * (w / 2 - .15), b * (h / 2 - .15), .02)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for l, u in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))): l[lay].uv = u
    add(bm, mat('art_' + name, None, 'art_' + name, 1, .8, 0), q, False, 0, solid=False, uv=False)
At.dense = 1.4; frame('hills', -12.9, 17.1, Z0 + .13, 3.3, 4.1); frame('rainbow', -9.0, 17.9, Z0 + .13, 2.9, 3.6); frame('whale', 14.9, SH + 2.5, SZ - 1.0, 3.7, 4.6, rx=-9)
# ---------- кошик з ковдрою біля пуфа, іграшки на підлозі
At.dense = 1.; [box(pal[c], (x, .35 + y, z), (.75, .75, .75), .07, ry=a) for x, y, z, a, c in ((.2, .2, 17.6, 12, 'sage'), (1.2, .2, 18.2, -20, 'mustard'), (.65, .95, 17.9, 34, 'rose'))]
# ---------- гірлянда
At.dense = .6; WIRE = mat('wire', '#5c5a4e', rough=.8); GLOW = mat('glow', '#fff0d0', emit=('#ffcf8a', 14.)); hooks = [on(u, Z0 + .7, 1.25, s) for s, us in ((-1, (1.5, 8, 14.5, 21, 26.6)), (1, (21, 14.5, 8, 1.5))) for u in us]; wire = []; LIGHTS = []
for a, b in zip(hooks, hooks[1:]):
    for t in np.linspace(0, 1, 15)[:-1]: wire.append(a.lerp(b, t) - Vector((0, 1.0 * 4 * t * (1 - t), 0)))
tube(WIRE, wire + [hooks[-1]], .035, 6)
for i in range(3, len(wire), 5): p = wire[i]; rod(WIRE, p, p - Vector((0, .22, 0)), .06, n=8); ball(GLOW, p - Vector((0, .4, 0)), (.16, .21, .16), n=12); LIGHTS.append(p - Vector((0, .4, 0)))
# паперовий ліхтар
LAN = mat('lantern', '#fff3dc', rough=.9, emit=('#ffcf90', .6)); lc = Vector((13.2, 20.0, 5.5)); pr = [(1.95 * math.sin(a) * (1 + .03 * (k % 2)), -1.75 * math.cos(a)) for k, a in enumerate(np.linspace(.16, math.pi - .16, 41))]; lathe(LAN, pr, T(lc), 56, False, 0); rod(WIRE, lc + Vector((0, 2.0, 0)), on(LEN - (13.2 / math.cos(SL)), 5.5, 0, 1), .035, n=6) if False else rod(WIRE, lc + Vector((0, 1.7, 0)), (13.2, K + (W - 13.2) * math.tan(SL), 5.5), .035, n=6)

# ---------- товари й силуети
from functools import reduce
things = {}
for name, g in json.load(open(HERE + '/goods.json')).items():
    At.dense = 1.
    if name.startswith('soon:'):
        k = name[5:]; M = T(g['at'], g.get('ry', 0), g.get('rx', 0)); At.group, At.thing, At.M = 'soon', k, M; soon.ITEMS[k](); At.M = Matrix(); things[k] = M
    else:
        At.group, At.thing = 'goods', name; Rm = reduce(lambda m, r: Matrix.Rotation(rad(r[1]), 4, r[0].upper()) @ m, g['rot'], Matrix()); old = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=f'{GOODS}/{name}.glb'); new = [o for o in bpy.data.objects if o not in old]; ms = [o for o in new if o.type == 'MESH']
        for o in ms: Wm = o.matrix_world.copy(); o.parent = None; o.data.transform(CI @ Wm); o.matrix_world = Matrix()
        pts = np.array([(Rm @ v.co)[:] for o in ms for v in o.data.vertices]); lo, hi = pts.min(0), pts.max(0); x, y, z = g.get('at') or g['top']; M = T((x - (lo[0] + hi[0]) / 2, y - (lo[1] if 'at' in g else hi[1]), z - (lo[2] + hi[2]) / 2)) @ Rm; things[name] = M
        for o in ms:
            o.data.transform(C @ M)
            if o.data.uv_layers: o.data.uv_layers[0].name = 'UV0'
            keep(o)
        for o in new:
            if o not in ms: bpy.data.objects.remove(o)
At.thing = None

# ---------- світло: низьке сонце крізь мансардні вікна, небо, теплі лампи
occ = [];
def blocker(a, b, c, d): bm = bmesh.new(); bm.faces.new([bm.verts.new(C @ Vector(p)) for p in (a, b, c, d)]); me = bpy.data.meshes.new('occ'); bm.to_mesh(me); me.materials.append(mat('occ', '#efe6da', rough=1)); o = bpy.data.objects.new('occ', me); scene.collection.objects.link(o); o.visible_camera = False; occ.append(o)
blocker((-W, 0, Z1), (W, 0, Z1), (W, K, Z1), (-W, K, Z1)); blocker((-W, K, Z1), (W, K, Z1), (0, R, Z1), (0, R, Z1 + .001))
def area(p, n, w, h, col, e, up=(0, 1, 0)):
    l = bpy.data.lights.new('a', 'AREA'); l.shape = 'RECTANGLE'; l.size, l.size_y, l.energy, l.color = w, h, e, lin(col); o = bpy.data.objects.new('a', l); scene.collection.objects.link(o); n = Vector(n).normalized(); X = Vector(up).cross(n).normalized(); Y = n.cross(X); m = Matrix((X, Y, n)).transposed().to_4x4(); o.matrix_world = C @ Matrix.Translation(p) @ m; o.visible_camera = False; return o
nrm = lambda s: Vector((-s * math.sin(SL), -math.cos(SL), 0))
for s, u0, u1, z0, z1 in SKY: area(on((u0 + u1) / 2, (z0 + z1) / 2, -1.0, s), -nrm(s), z1 - z0, u1 - u0, '#e6edff', 4600 * (z1 - z0) * (u1 - u0) / 100, up=(0, 0, 1))
area((0, rc, Z0 + .05), (0, 0, -1), 4.6, 4.6, '#d6e4ff', 420)
area((0, 15, Z1 - .5), (0, 0, 1), 22, 13, '#ffe9d0', 4600)                                      # м'яке світло з-за спини глядача
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 13; sun.color = lin('#ffdca6'); sun.angle = rad(1.3); so = bpy.data.objects.new('sun', sun); scene.collection.objects.link(so); so.matrix_world = (C.to_3x3() @ Vector((.60, -.70, -.50))).to_track_quat('-Z', 'Y').to_matrix().to_4x4()
sp = bpy.data.lights.new('sp', 'SPOT'); sp.energy = 900; sp.color = lin('#ffcf94'); sp.spot_size = rad(120); sp.spot_blend = .6; sp.shadow_soft_size = .3; o = bpy.data.objects.new('sp', sp); scene.collection.objects.link(o); o.matrix_world = Matrix.Translation(C @ (HD @ Vector((0, -.7, 0)))) @ (C.to_3x3() @ (HD.to_3x3() @ Vector((0, -1, 0)))).to_track_quat('-Z', 'Y').to_matrix().to_4x4()
pt = bpy.data.lights.new('ln', 'POINT'); pt.energy = 700; pt.color = lin('#ffd39a'); pt.shadow_soft_size = 2.4; o = bpy.data.objects.new('ln', pt); scene.collection.objects.link(o); o.location = C @ (lc - Vector((0, 2.6, 0)))
scene.world = bpy.data.worlds.new('w'); scene.world.use_nodes = True; scene.world.node_tree.nodes['Background'].inputs[1].default_value = 0
scene.render.engine = 'CYCLES'; cy = scene.cycles; cy.device = 'CPU'; cy.max_bounces = 8; cy.diffuse_bounces = 6; cy.glossy_bounces = 3; cy.transparent_max_bounces = 12; cy.sample_clamp_indirect = 8; cy.caustics_reflective = cy.caustics_refractive = False; scene.view_settings.view_transform = 'Standard'
json.dump({'things': {k: [list(r) for r in M] for k, M in things.items()}, 'glass': [[list(p) for p in g] for g in GLASS], 'lights': [list(p) for p in LIGHTS]}, open(f'{OUT}/scene.json', 'w'))
tris = {}; import collections; TM = collections.Counter()
for o in OBJ: TM[o['group'] + ':' + o.data.materials[0].name] += sum(len(p.vertices) - 2 for p in o.data.polygons)
print('TOP', TM.most_common(22))

for o in OBJ: tris[o['group']] = tris.get(o['group'], 0) + sum(len(p.vertices) - 2 for p in o.data.polygons)
print('TRIS', tris, flush=True)
for o in OBJ: o.hide_render = False
bpy.context.preferences.filepaths.save_version = 0; bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(f'{OUT}/room.blend'))
