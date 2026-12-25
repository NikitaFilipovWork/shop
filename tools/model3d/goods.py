"""Моделі товарів за фото з їхніх сторінок. python goods.py ПАПКА_З_ФОТО КУДИ [ключ…]; фото лежать як ПАПКА/<ключ>/<номер>.webp, 800×800."""
import sys, os
from kit import *
SRC, OUT = sys.argv[1], sys.argv[2]
def px(k, cx, y0, *pts): return [((x - cx) / k, (y0 - y) / k) for x, y in pts]
def flat(c, w=8, h=8): return np.full((h, w, 3), c[::-1] if not isinstance(c, str) else [int(c[i:i + 2], 16) for i in (5, 3, 1)], 'u1')
def penal(P):                                                       # пенал 22×8,5×4,5
    K = Kit(); F = rect(P(3), [(62, 307), (793, 222), (793, 517), (62, 620)], 1320, 510); B = rect(P(4), [(86, 325), (793, 236), (793, 515), (86, 628)], 1320, 510); o = rrect(21.6, 8.2, 4.09, k=16)
    f = B[120:390, 200:1120]; st = np.hstack([f, f[:, ::-1], f, f[:, ::-1]]); st = cv2.resize(st, (2048, 180)); st = np.vstack([np.full((26, 2048, 3), 24, 'u1'), st, np.full((8, 2048, 3), 24, 'u1')])
    for y in (10, 16): st[y:y + 3, ::6] = 62; st[y:y + 3, 1::6] = 62
    blk = K.mat('#17181b', rough=.75); K.prism(o, -2.1, 2.1, .12, K.mat(tex=F, dim=.88, rough=.9), K.mat(tex=B, dim=.88, rough=.9), K.mat(tex=st, dim=.85, rough=.9), dome=.32)
    for z in (2.1, -2.1): K.tube(np.c_[offset(o, -.04), np.full(len(o), z)], .15, blk, True)
    teal = K.mat('#6fd6d2', rough=.45); K.box((-7.9, 4.05, 1.75), (.9, .35, .5), .12, teal); K.ribbon(spline([(-6.75 + 4.32 * np.cos(np.radians(a)), 4.32 * np.sin(np.radians(a)), z) for a, z in ((103, 1.75), (120, 1.8), (138, 1.9), (154, 2.0))], 14), .42, .13, teal, (0, 0, 1)); return K
def bottle(P):                                                      # пляшка 350 мл
    K = Kit(); s = 45.; cx = 443; im = P(1); q = lambda *a: [(r / s, (790 - y) / s) for r, y in a]
    cap = K.mat('#0f95ee', rough=.22); dark = K.mat('#0b3f96', rough=.25)
    body = fil(q((112, 262), (128, 272), (146, 292), (147, 330), (137, 440), (134, 540), (143, 660), (148, 712), (146, 742), (128, 776), (100, 789), (0, 784)), [0, .3, .5, .8, 3, 2, 2, .5, .6, .6, .4, 0], k=8)
    y = np.linspace(0, 1, 512); base = np.dstack([np.interp(y, [0, .1, .8, .87, .95, 1], c) for c in ([214, 226, 232, 170, 140, 150], [120, 138, 140, 70, 40, 50], [10, 14, 16, 12, 12, 12])]).reshape(512, 1, 3)
    tex = np.dstack([np.repeat(base, 1024, 1), np.full((512, 1024), 205.)]).astype('u1'); K.lathe(body, K.mat(tex=tex, rough=.08, blend=True))
    pr = im[405:705, 335:545]; bg = cv2.medianBlur(im, 5)[405:705, 335:545]; row = np.median(im[405:705, 318:332], axis=1, keepdims=True); k = key(pr, row, 22, 60); k[k[..., 3] == 0, :3] = (190, 110, 20); k = cv2.resize(k, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
    yy = np.linspace(405, 705, 24); rp = np.interp(yy, [330, 440, 540, 660, 712], [147, 137, 134, 143, 148]) + 1.2; th = .92; X = np.linspace(-th, th, 40)
    v = np.dstack([rp[:, None] / s * np.sin(X), np.repeat((790 - yy)[:, None] / s, 40, 1), rp[:, None] / s * np.cos(X)]).reshape(-1, 3); u = (cx + rp[:, None] * np.sin(X) - 335) / 210; K.add(v, quad(24, 40), np.c_[u.ravel(), np.repeat((yy - 405) / 300, 40)], K.mat(tex=k, rough=.3, blend=True))
    K.tube([(.1, .5, 0), (0, 5, 0), (0, 11.6, 0)], .2, K.mat('#8fd0f8', rough=.4))
    K.lathe(fil(q((84, 246), (118, 248), (120, 262), (112, 268)), .1), dark); rib = fil(q((0, 128), (100, 130), (121, 142), (126, 158), (126, 232), (121, 246), (84, 247)), [0, .3, .3, .2, .3, .15, 0]); K.lathe(rib, cap)
    for a in np.arange(24) / 24 * TAU: K.sweep([(126.5 / s * np.sin(a), 12.4, 126.5 / s * np.cos(a)), (126.5 / s * np.sin(a), 13.8, 126.5 / s * np.cos(a))], rrect(.16, .1, .04, k=2), cap, (np.cos(a), 0, -np.sin(a)))
    a = np.linspace(0, np.pi / 2, 20); K.lathe(np.c_[np.sin(a) * 2.08, 14.7 + np.cos(a) * 2.42], cap)       # ковпачок і рухома кришка-дуга
    a = np.linspace(-.12, np.pi + .12, 40); K.sweep(np.c_[np.cos(a) * 2.16, 14.9 + np.sin(a) * 2.4, 0 * a], rrect(2.0, .34, .12), cap, (0, 0, 1)); K.box((0, 15.0, 2.0), (.75, .5, .3), .15, cap)
    K.ring((0, 11.75, 0), 2.86, .16, cap, 'xz'); K.box((-3.25, 11.55, 0), (.55, .5, .7), .15, cap)
    K.ribbon(spline([(-3.4, 11.3, .1), (-3.75, 9, .15), (-4.6, 5.5, .2), (-5.3, 2.4, .15), (-5.55, 1.1, 0), (-5.25, .85, -.1), (-4.7, 1.4, -.2), (-4.15, 4, -.25), (-3.6, 8, -.2), (-3.3, 11.3, -.1)], 70), .62, .1, K.mat('#1c9cf0', rough=.7), (.25, 0, 1)); return K
def mug(P):                                                         # термокружка 510 мл
    K = Kit(); s = 46.; im = P(1); q = lambda *a: [(r / s, (795 - y) / s) for r, y in a]; mint = K.mat('#80bdb1', rough=.42); lid = K.mat('#78c0b0', rough=.4); steel = K.mat('#c9c9c9', rough=.28, metal=1)
    K.lathe(fil(q((194, 144), (187, 290), (170, 590), (158, 770), (140, 794), (0, 790)), [0, 0, 0, .3, .5, 0]), mint); K.lathe(fil(q((180, 92), (202, 94), (203, 112), (199, 142), (193, 147)), [0, .1, .2, .1, 0]), steel)
    W, H = 2048, 512; u, v = np.meshgrid(np.arange(W) / W, np.arange(H) / H); r = np.sin(TAU * (64 * u + 2.2 * v)); edge = np.clip(np.minimum(v, 1 - v) * 30 - 1.2, 0, 1); r = r * edge
    K.lathe(fil(q((187, 268), (193, 272), (178, 590), (170, 595)), [0, .06, .06, 0]), K.mat(tex=np.clip(A([166, 182, 88.]) + r[..., None] * A([10, 10, 12.]), 0, 255).astype('u1'), rough=.6, normal=nmap(r, .35)))
    lg = im[180:255, 295:530]; k = key(lg, np.median(lg.reshape(-1, 3), 0), 14, 50); k[..., :3] = 246; k = cv2.resize(k, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC); a = np.arcsin(117 / 192.); K.lathe(q((193.6, 180), (190.4, 255)), K.mat(tex=k, rough=.4, blend=True), th=(-a, a), n=30)
    K.lathe(fil(q((0, 60), (118, 58), (124, 50), (138, 14), (160, 10), (166, 22), (171, 58), (200, 74), (204, 90), (200, 97), (180, 97)), [0, .1, .1, .15, .3, .2, .25, .15, .15, .1, 0]), lid)
    t = np.linspace(-np.pi / 2, np.pi / 2, 24); h = np.r_[[(-2.45, -.2)], np.c_[np.sin(t) * 2.45, -.2 - np.cos(t) * 2.3], [(2.45, -.2)]]                       # відкидна половинка
    T = K.T; K.T = rot('x', 90); K.o = A([0, 795 / s - .9, 0]); K.prism(h, -.42, 0, .06, lid, lid, lid, rings=4); K.T, K.o = T, np.zeros(3)
    K.lathe([(0, 16.5), (.2, 16.48), (.24, 16.38), (.24, 16.2)], lid, n=20)
    K.box((0, (795 - 57) / s, 3.62), (2.6, 1.35, 1.0), .25, lid); T = K.T; K.o = A([0, (795 - 8) / s, -3.22]); K.T = rot('x', -90); K.prism(rrect(.95, .34, .16), -.05, .012, 0, *[K.mat('#0b0f0e', rough=.9)] * 3); K.T, K.o = T, np.zeros(3); return K
def lunch(P):                                                       # ланчбокс
    K = Kit(); s = 44.; F = rect(P(2), [(130, 12), (675, 12), (675, 786), (130, 786)], 1090, 1548); W, H = 545 / s, 774 / s; yel = K.mat('#f7cf1d', rough=.32); blk = K.mat('#1a1a1c', rough=.55)
    o = rrect(W, H, 2.1, k=12); K.prism(o, 1.1, 2.75, .45, K.mat(tex=F, rough=.42), None, yel, dome=.1)
    lo = [offset(o, d) for d in (-.35, -.42, -.7, -1.0)]; zs = [1.15, .6, -2.3, -2.85]; v = np.vstack([np.c_[np.vstack([q, q[:1]]), np.full(len(q) + 1, z)] for q, z in zip(lo, zs)]); K.add(v, quad(4, len(o) + 1), None, blk)
    K.prism(lo[-1], -2.95, -2.84, .05, None, blk, blk); K.prism(offset(o, -.12), .75, 1.12, .1, None, yel, blk)
    for x in (-1, 1):
        K.box((x * (W / 2 + .3), (400 - 402) / s, 1.35), (.62, 8.6, 1.9), .25, yel)
        for y in (200, 592): K.box((x * (W / 2 + .3), (399 - y) / s, 1.75), (.95, 1.15, 1.5), .3, yel)
    return K
def bag(P):                                                         # сумка для ланчу 25×18×15
    K = Kit(); F = rect(P(3), [(196, 330), (553, 330), (551, 792), (195, 792)], 900, 1165); B = rect(P(5), [(250, 326), (606, 326), (606, 794), (251, 794)], 900, 1165); H, W = 23.5, 18.; pk = K.mat('#f7a8cf', rough=.85)
    n = 26; t = np.linspace(0, 1, n); D = np.interp(t, [0, .75, 1], [5.2, 13.4, 14.6]); y = H * (1 - t); puff = np.sin(np.pi * t) * .35
    x = np.linspace(-1, 1, 25)
    for sg, tex in ((1, F), (-1, B)):
        v = np.vstack([np.c_[sg * x * W / 2, np.full(25, y[i]), sg * (D[i] / 2 + puff[i] * (1 - x ** 4))] for i in range(n)]); K.add(v, quad(n, 25), np.c_[np.tile((x + 1) / 2, n), np.repeat(t, 25)], K.mat(tex=tex, dim=.9, rough=.85))
    side = B[380:1165, 60:840]; ms = K.mat(tex=side, dim=.88, rough=.85); w = np.linspace(-1, 1, 25)
    for sg in (1, -1):
        v = np.vstack([np.c_[sg * (W / 2 - 3.0 * (1 - t[i]) ** .8 * (1 - np.abs(w)) ** 1.0), np.full(25, y[i]), -sg * w * D[i] / 2] for i in range(n)]); K.add(v, quad(n, 25), np.c_[np.tile((w + 1) / 2, n), np.repeat(t, 25)], ms)
    K.add([(-W / 2, 0, D[-1] / 2), (W / 2, 0, D[-1] / 2), (-W / 2, 0, -D[-1] / 2), (W / 2, 0, -D[-1] / 2)], [(0, 2, 1), (1, 2, 3)], A([(0, 0), (1, 0), (0, 1), (1, 1.)]), ms)
    v = np.vstack([np.c_[x * W / 2, np.full(25, H - .5 * (1 - abs(z))), np.full(25, z * 2.6)] for z in (-1, -.15, .15, 1)]); K.add(v, quad(4, 25), None, pk); K.tube([(-W / 2, H - .42, 0), (W / 2, H - .42, 0)], .16, K.mat('#e889b8', rough=.5))
    top = [(-W / 2, H, 2.6), (W / 2, H, 2.6), (W / 2 - 3, H, 0), (W / 2, H, -2.6), (-W / 2, H, -2.6), (-W / 2 + 3, H, 0)]
    pt = [np.linspace(top[i], top[(i + 1) % 6], 10, endpoint=False) for i in range(6)]; K.sweep(np.vstack(pt), rrect(.9, .2, .08, k=2), pk, (0, 1, 0), True)
    f = lambda px_, py: ((px_ - 374) / 357 * W, H - (py - 330) / 462 * H)
    for sg in (1, -1):
        pts = [(262, 410), (263, 330), (280, 240), (310, 140), (345, 50), (374, 18), (403, 50), (438, 140), (470, 240), (491, 330), (492, 405)]; z = [2.85, 2.72, 2.6, 2.3, 1.8, 1.6, 1.8, 2.3, 2.6, 2.72, 2.85]; pts = [(*f(*a), b) for a, b in zip(pts, z)]; pts[0] = (*pts[0][:2], 3.45); pts[-1] = (*pts[-1][:2], 3.45)
        path = spline(pts, 90); path[:, 2] *= sg; q = np.gradient(path, axis=0); wd = np.c_[-q[:, 1], q[:, 0], 0 * q[:, 0]]; K.ribbon(path, 2.2, .16, pk, wd)
    K.ribbon(spline([(W / 2 - .2, H - .1, 0), (W / 2 + 1.2, H - 1.2, 0), (W / 2 + 2.1, H - 4, .1), (W / 2 + 2.4, H - 7, .2)], 24), 1.1, .14, pk, (0, 0, 1)); K.box((W / 2 + 2.45, H - 8, .2), (.35, 2.2, 1.2), .12, K.mat(tex=side[:300, :160], rough=.85)); return K
def markers(P):                                                     # фломастери, коробка
    K = Kit(); im = P(1); F = rect(im, [(184, 112), (609, 127), (600, 797), (187, 775)], 1000, 1560); T = rect(im, [(199, 8), (608, 22), (608, 119), (199, 105)], 950, 230); W, H, D = 10.3, 16.2, 1.5
    F = cv2.addWeighted(F, 1.5, cv2.GaussianBlur(F, (0, 0), 3), -.5, 0); blue = '#1f4fa3'; b = K.mat(blue, rough=.35); e = cv2.resize(cv2.GaussianBlur(F[:, 8:40], (1, 31), 0), (64, 1560)); r = cv2.resize(cv2.GaussianBlur(F[:, :30], (1, 31), 0), (64, 1560))
    q = lambda v: K.add(v[0], [(0, 2, 1), (1, 2, 3)], A([(0, 0), (1, 0), (0, 1), (1, 1.)]), v[1]); x, z = W / 2, D / 2
    q(([(-x, H, z), (x, H, z), (-x, 0, z), (x, 0, z)], K.mat(tex=F, dim=.95, rough=.35))); q(([(x, H, -z), (-x, H, -z), (x, 0, -z), (-x, 0, -z)], b)); q(([(x, H, z), (x, H, -z), (x, 0, z), (x, 0, -z)], K.mat(tex=e, dim=.9, rough=.35))); q(([(-x, H, -z), (-x, H, z), (-x, 0, -z), (-x, 0, z)], K.mat(tex=r, dim=.9, rough=.35)))
    q(([(-x, H, -z), (x, H, -z), (-x, H, z), (x, H, z)], b)); q(([(-x, 0, z), (x, 0, z), (-x, 0, -z), (x, 0, -z)], K.mat('#f2f2f2', rough=.5)))
    tw = W * .955; f = lambda x_, y_: ((x_ - 403) / 409 * tw, H + 2.5 - (y_ - 9 - (x_ - 199) * .034) / 97 * 2.5); hole = fil([f(333, 72), f(468, 84), f(463, 62), f(400, 27), f(337, 58)], .12, True, 4); hm = np.zeros(T.shape[:2], 'u1'); cv2.fillPoly(hm, [(A([((x_ + tw / 2) / tw * 950, (H + 2.5 - y_) / 2.5 * 230) for x_, y_ in hole])).astype('i4')], 255); T[cv2.dilate(hm, np.ones((21, 21))) > 0] = T[20, 700]; o = rrect(tw, 2.5, [0, 0, .25, .25], 0, H + 1.25)
    K.prism(o, -z, -z + .05, 0, K.mat(tex=T, dim=.95, rough=.35), b, b, hole=hole); return K
def timer(P):                                                       # таймер-олівець: три фото — три сторони по 120°
    K = Kit(); s = 48.; a = 231.; cx = 399; h = lambda t: a * np.cos(np.pi / 6) / np.cos((t + np.pi / 6) % (np.pi / 3) - np.pi / 6)
    y0 = 755.
    kz = lambda y: np.interp(y, [50, 250, y0], [.06, .1, .175])
    def part(rows, rad, mats, edge=lambda y: 60, k_=1.):
        for k in range(3):
            t = np.radians(A([np.linspace(edge(y) - 120, edge(y), 61) for y in rows])); R = A([rad(y, q) for y, q in zip(rows, t)]); X, Z, Y = R * np.sin(t), R * np.cos(t), np.repeat(rows[:, None], 61, 1); al = -k * TAU / 3
            uv = np.c_[((cx + X * k_) / 800).ravel(), ((Y + kz(Y) * Z) / 800).ravel()]; v = np.dstack([X * np.cos(al) + Z * np.sin(al), y0 - Y, Z * np.cos(al) - X * np.sin(al)]) / s; K.add(v.reshape(-1, 3), quad(len(rows), 61), uv, mats[k])
    ims = [P(k) for k in (1, 2, 3)]; mats = [K.mat(tex=cv2.resize(i, (1200, 1200), interpolation=cv2.INTER_CUBIC), dim=.9, rough=.5, q=88) for i in ims]
    part(np.r_[np.linspace(6, 12, 5), np.linspace(16, 238, 30)], lambda y, t: np.full_like(t, np.interp(y, [6, 7, 9, 12, 52, 238], [0, 5, 9, 13, 41, 163])), mats)
    pk = K.mat('#e98fcd', rough=.5); K.lathe([(163 / s, (y0 - 238) / s), (155 / s, (y0 - 245) / s), (0, (y0 - 245) / s)], K.mat('#d98a4a', rough=.6))
    def body(y, t):
        c = 163 + max(0, y - 243) * .72 - 5 * np.exp(-max(0, y - 243) / 3); hx = h(t); hx = hx - 9 * np.clip(1 - np.abs((t % (np.pi / 3)) - np.pi / 6) / .1, 0, 1) ** 2; k = 7.; return -np.logaddexp(-c / k, -hx / k) * k - np.interp(y, [y0 - 8, y0], [0, 6]) ** 1.0
    part(np.r_[243:360:36j, 365:750:10j, 752, y0], body, mats, lambda y: np.interp(y, [300, 345], [44, 30]), .985); t = np.linspace(-np.pi, np.pi, 73); r = body(y0, t); K.add(np.vstack([[0, 0, 0], np.c_[r * np.sin(t), 0 * t, r * np.cos(t)] / s]), [(0, i + 1, i) for i in range(1, 73)], None, pk); return K
TILT = rot('z', -30)
def refill(P):                                                      # стрижень 129 мм
    K = Kit(); w = K.mat('#cfdbe4', rough=.3); K.lathe(fil([(.05, 12.9), (.21, 12.9), (.215, 2.35), (.25, 2.3), (.25, 1.75), (.2, 1.7), (.15, 1.65), (.14, .8)], .03, k=3), w, n=36); K.lathe([(.0, 12.7), (.2, 12.7)], K.mat('#dfe6ea'), n=36)
    K.lathe(fil([(.0, .98), (.17, .98), (.18, .25), (.23, .22), (.23, 0), (0, 0)], .03, k=3), K.mat('#141416', rough=.4), n=36); return K
def upright(im, a, b, half, w, h):
    """Смуга фото вздовж осі a→b (a — верх) завширшки 2·half."""
    a, b = A(a, float), A(b, float); d = (b - a) / np.linalg.norm(b - a); n = A([-d[1], d[0]]) * -1; return rect(im, [a - n * half, a + n * half, b + n * half, b - n * half], w, h)
def ball(P):                                                        # кулькова ручка Ultron Neo
    K = Kit(); s = 56.; L = 836 / s; col = '#4a83a6'; body = K.mat(col, rough=.35); navy = K.mat('#14307c', rough=.2); chrome = K.mat('#d5d5d5', rough=.15, metal=1); r = .36
    K.lathe(fil([(r, L - 4), (r, 1.62), (r - .05, 1.55), (.26, 1.55)], [0, .05, .03, 0]), body, n=48); K.lathe(fil([(.29, 1.58), (.28, 1.2), (.2, .75), (.14, .72), (.09, .4), (.05, .38), (.035, .02), (0, 0)], .03, k=3), chrome, n=36)
    K.lathe(fil([(0, L), (.3, L - .02), (.41, L - .35), (.43, L - 4.1), (.37, L - 4.1)], [0, .1, .1, .03, 0]), body, n=48)
    a, b = (592, 60), (206, 757); t = upright(P(1), a, b, 20, 160, 3000); rows = slice(1150, 2280); tx = t[rows]; bg = np.median(tx, axis=1, keepdims=True); k = key(tx, bg, 40, 95); k[..., :3] = 238; k[:, :24, 3] = 0; k[:, 112:, 3] = 0
    y = lambda v: L - .3 - v / 3000 * (796.7 / s); K.lathe([(r + .006, y(1150)), (r + .006, y(2280))], K.mat(tex=k, rough=.4, blend=True), th=(-1.2, 1.2), n=24)
    c = upright(P(2), (573, 88), (470, 262), 17, 160, 940); K.o = A([0, 0, 0]); K.prism(rrect(.5, 3.7, .22, 0, L - 2.15), .62, .74, .05, K.mat(tex=c[40:900, 28:132], dim=.9, rough=.2), navy, navy); K.box((0, L - .4, .5), (.45, .4, .4), .1, navy); K.lathe(fil([(0, L + .06), (.24, L + .05), (.3, L - .05)], .05), navy, n=36); return K
def gel(P):                                                         # гелева ручка Shift
    K = Kit(); s = 53.; im = P(4); y = lambda v: (797 - v) / s; r = 19.5 / s; navy = K.mat('#141c52', rough=.3); chrome = K.mat('#d5d5d5', rough=.15, metal=1); H = 1600
    t = im[355:560, 374:410]; k = cv2.resize(key(t, np.median(t, axis=(0, 1)), 60, 130), None, fx=5, fy=5, interpolation=cv2.INTER_CUBIC); q = np.arcsin(17.6 / 19.8); q0 = np.arcsin(17 / 19.8); K.lathe([(r * 1.02 + .005, y(355)), (r * 1.025 + .005, y(560))], K.mat(tex=mono(k * (np.abs(np.arange(180) - 88) < 60)[None, :, None], (70, 25, 40)).astype('u1'), rough=.3, blend=True), th=(-q, q0), n=24); K.lathe(fil([(r, y(186)), (r * 1.03, y(690)), (r * .96, y(702)), (.2, y(702))], [0, .05, .03, 0]), K.mat('#ee5468', rough=.22), n=48)
    K.lathe(fil([(r * .97, y(700)), (r * .92, y(725)), (r * .8, y(745)), (.17, y(768)), (.08, y(778)), (.04, y(780)), (.03, y(795)), (0, y(796))], .04, k=3), chrome, n=36); K.lathe(fil([(0, y(2)), (.4, y(2)), (.46, y(8)), (.47, y(172)), (.4, y(173)), (r + .01, y(173)), (r + .01, y(189))], [0, .05, .05, .03, .02, 0, 0]), navy, n=48)
    K.T = rot('y', 90); K.prism(rrect(.42, 3.5, .1, 0, y(14) - 1.75), .62, .76, .04, navy, navy, navy); K.box((0, y(28), .52), (.4, .8, .4), .08, navy); K.T = np.eye(3); return K
def portfolio(P):                                                   # портфель А3
    K = Kit(); s = 16.; F = rect(P(1), [(8, 179), (793, 179), (793, 757), (8, 757)], 1570, 1156); W, H = 785 / s, 578 / s; pu = K.mat('#a876cd', rough=.8); o = rrect(W, H, [.3, .3, 5.6, 5.6], 0, H / 2, 12); D = 1.3
    c = P(1)[628:750, 442:768]; b = np.vstack([np.hstack([c, c[:, ::-1], c]), np.hstack([c[::-1, ::-1], c[::-1], c[::-1, ::-1]])] * 3)[:578, 60:845].copy();   # зворот: та сама тканина без персонажа m = np.zeros((578, 785), 'u1'); cv2.fillPoly(m, [((offset(o, -.9) * A([1, -1]) + A([W / 2, H])) * 16).astype('i4')], 255); b[m == 0] = (205, 118, 168)
    st = np.full((64, 512, 3), (196, 112, 160), 'u1'); st[26:38] = (170, 92, 138); st[29:35, ::5] = (215, 150, 190)
    K.prism(o, -D, D, .1, K.mat(tex=F, dim=.92, rough=.5), K.mat(tex=b, dim=.95, rough=.5), K.mat(tex=st, dim=.9, rough=.85), dome=.25, rings=14)
    for z in (D, -D): K.tube(np.c_[offset(o, -.15), np.full(len(o), z)], .22, pu, True, 8)
    f = lambda a, b_: ((a - 400.5) / s, (757 - b_) / s)
    for sg in (1, -1):
        p = [(*f(265, 196), D + .22), (*f(280, 178), D + .1), (*f(330, 115), .95), (*f(375, 68), .7), (*f(412, 50), .6), (*f(450, 68), .7), (*f(495, 115), .95), (*f(538, 178), D + .1), (*f(553, 196), D + .22)]; path = spline(p, 60); path[:, 2] *= sg; q = np.gradient(path, axis=0); K.ribbon(path, 2.6, .25, pu, np.c_[-q[:, 1], q[:, 0], 0 * q[:, 0]])
    return K
def covers(K, W, H, D, front, back, spine, inner, r=.5, th=.14):
    """Папка: дві обкладинки й корінець ліворуч, усередині порожньо."""
    o = rrect(W, H, [.05, r, r, .05], 0, H / 2); lo = K.mat(inner, rough=.5); K.prism(o, D / 2 - th, D / 2, 0, front, lo, lo); K.prism(o, -D / 2, -D / 2 + th, 0, lo, back, lo)
    z = np.linspace(D / 2, -D / 2, 9); bow = -W / 2 - .18 * (1 - (2 * z / D) ** 4); v = np.vstack([np.c_[bow[::-1], np.full(9, yy), z[::-1]] for yy in (H, 0)]); K.add(v, quad(2, 9), np.c_[np.tile(np.linspace(0, 1, 9), 2), np.repeat([0, 1.], 9)], spine)
    v2 = v.copy(); v2[:, 0] += th; K.add(v2, quad(2, 9, True), None, lo)
    for yy, fl in ((H, False), (0, True)): K.add(np.vstack([np.c_[bow[::-1], np.full(9, yy), z[::-1]], np.c_[bow[::-1] + th, np.full(9, yy), z[::-1]]]), quad(2, 9, not fl), None, lo)
def clipfolder(P):                                                  # папка-швидкозшивач
    K = Kit(); F = rect(P(1), [(110, 16), (692, 19), (687, 781), (108, 781)], 1000, 1310); g = '#2f454b'; sp = cv2.resize(cv2.GaussianBlur(F[:, 4:14], (1, 9), 0), (64, 1310)); covers(K, 23.6, 31, 2, K.mat(tex=F, dim=.92, rough=.45), K.mat(g, rough=.45), K.mat(tex=sp, dim=.9, rough=.4), g)
    m = K.mat('#cfcfcf', rough=.25, metal=1); K.tube([(-9.6, 10, -.5), (-9.6, 21, -.5)], .14, m); K.box((-3 + 3.6, 15.2, -.45), (20.5, 29.5, .5), .05, K.mat('#f6f6f4', rough=.9), .01); return K
def ringfolder(P):                                                  # папка на 2 кільцях
    K = Kit(); im = P(1); F = rect(im, [(186, 46), (656, 36), (651, 698), (184, 778)], 1060, 1280); S = rect(im, [(150, 45), (185, 47), (184, 777), (149, 763)], 128, 1280); g = '#23285f'; covers(K, 26, 31.5, 2.6, K.mat(tex=F, dim=.92, rough=.45), K.mat(g, rough=.45), K.mat(tex=S, dim=.92, rough=.4), g)
    m = K.mat('#d2d2d2', rough=.2, metal=1);
    for y in (11.7, 19.7): a = np.linspace(0, TAU, 30, endpoint=False); K.tube(np.c_[-10.4 + .8 * np.cos(a), np.full(30, y), -.15 + .8 * np.sin(a)], .13, m, True, 10)
    return K
def bin_(P):                                                        # настільний контейнер
    K = Kit(); blk = K.mat('#26272a', rough=.55); ins = K.mat('#0c0c0e', rough=.9); R, H = 7.1, 16.; K.lathe(fil([(5.2, H - 1.1), (6.5, H - .02), (6.72, H - .1), (R - .05, 1.1), (R, 1.0), (R - .05, 0), (0, 0)], [0, .12, .12, 0, .1, .1, 0]), blk, n=96)
    K.lathe([(5.2, H - 1.1), (5.0, 1), (0, 1)], ins, inside=True, n=64); K.lathe([(5.15, H - 1.1), (5.2, H - 1.1)], ins)
    im = P(1); k = im[285:685, 290:520]; k = mono(key(k, np.median(k.reshape(-1, 3), 0), 45, 130), (232, 224, 216)); k = cv2.resize(k, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC); r = lambda y: np.interp(y, [1, 15.9], [R - .05, 6.72]) + .012; a = np.arcsin(115 / 283); y1, y2 = 12.6, 2.95
    t = np.linspace(-a, a, 30); tt = [(r(y1), y1), (r(y2), y2)]; K.lathe(tt, K.mat(tex=k, rough=.5, blend=True), th=(-a, a), n=30); return K
def erasers(P):                                                     # гумки в боксі
    K = Kit(); im = P(1); im2 = P(2); w = 1.86
    def cube(y, face, c, band):
        m = K.mat(c, rough=.75); K.box((0, y, 0), (w, w, w), .38, m, .3); fm = K.mat(tex=cv2.resize(face, None, fx=5, fy=5, interpolation=cv2.INTER_CUBIC), rough=.75); K.prism(rrect(w - .62, w * .62, .1, 0, y - .1), w / 2, w / 2 + .005, 0, fm, None, fm); K.box((0, y + .36, -.02), (.62, w - .66, w * .97), .1, K.mat(band, rough=.75), .05)
    pf = rect(im, [(478, 502), (552, 502), (552, 548), (478, 548)], 74, 46); yf = rect(im, [(118, 436), (182, 448), (182, 484), (118, 474)], 74, 46)
    cube(1.12, yf, '#eee48a', '#f078c8'); cube(3.02, pf, '#f277c6', '#35d3d3')
    T = K.T; K.T = rot('y', 90); K.prism(fil([(0, -.88), (.86, -.1), (.86, .62), (.42, .86), (0, .3), (-.42, .86), (-.86, .62), (-.86, -.1)], [.75, .55, .35, .3, .05, .3, .35, .55], True) + A([0, 4.74]), -.85, .85, .12, *[K.mat('#2fd6d2', rough=.75)] * 3); K.T = T
    pl = K.mat('#eaf3f6', rough=.25, alpha=.3); K.T = rot('x', -90); K.prism(rrect(2.35, 2.35, .42), 0, 5.75, .12, None, pl, pl); K.T = T
    ld = K.mat('#f1f6f8', rough=.3, alpha=.62); K.T = rot('x', -90); K.prism(rrect(2.75, 2.75, .5), 5.55, 6.55, .14, ld, ld, ld); K.T = T; K.box((0, 5.65, 1.42), (1.15, .75, .12), .1, ld)
    lg = upright(im2, (300, 325), (300, 540), 28, 224, 860); hsv = cv2.cvtColor(lg, cv2.COLOR_BGR2HSV); a = np.clip((hsv[..., 2].astype(float) - 215) / 25, 0, 1) * np.clip((62 - hsv[..., 1].astype(float)) / 25, 0, 1); k = np.dstack([np.full_like(lg, 250), (cv2.GaussianBlur(a, (0, 0), 2) * 255).astype('u1')])
    K.add([(-.5, 4.55, 1.19), (.5, 4.55, 1.19), (-.5, .7, 1.19), (.5, .7, 1.19)], [(0, 2, 1), (1, 2, 3)], A([(0, 0), (1, 0), (0, 1), (1, 1.)]), K.mat(tex=k, rough=.5, blend=True)); return K
def display(P):                                                     # дисплей-книга
    K = Kit(); F = rect(P(1), [(103, 7), (694, 7), (694, 796), (103, 796)], 1000, 1330); B = rect(P(4), [(104, 9), (697, 11), (697, 792), (103, 790)], 1000, 1330); g = '#1b3259'; covers(K, 23.2, 31, 1.3, K.mat(tex=F, dim=.95, rough=.5), K.mat(tex=B, dim=.95, rough=.5), K.mat(g, rough=.5), g, r=.6, th=.09)
    K.box((-.35, 15.5, 0), (22.3, 30.4, .95), .08, K.mat('#e9eef2', rough=.25), .02); return K
def charm(P):                                                       # брелок-підвіска
    K = Kit(); s = 60.; im = P(1); f = lambda *p: [((x - 408) / s, (685 - y) / s) for x, y in p]; m = K.mat('#d8d8d8', rough=.16, metal=1); gm = K.mat('#b9b9bb', rough=.07, metal=1)
    t = np.linspace(0, TAU, 72, endpoint=False); H = lambda sc, cx, cy, sy=1: np.c_[cx + sc * 16 * np.sin(-t) ** 3, cy + sc * sy * (13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))]
    lob = [(400, 345), (375, 290), (335, 245), (275, 222), (225, 235), (195, 280), (188, 330), (205, 375), (210, 420), (212, 480), (245, 525), (300, 538), (350, 522), (385, 480), (400, 440)]; rob = [(405, 345), (425, 300), (455, 250), (510, 222), (565, 232), (600, 270), (613, 325), (600, 380), (602, 430), (595, 485), (560, 530), (500, 540), (440, 505), (412, 445)]
    bx = (A(f((180, 0))[0]) * A([1, 0]) + A([0, f((0, 550))[0][1]]), A([f((620, 0))[0][0], f((0, 210))[0][1]])); crop = im[210:550, 180:620].copy(); hs = crop.max(2); crop[hs > 90] = (38, 34, 34); crop = cv2.convertScaleAbs(crop, alpha=1.25, beta=6); L = cv2.GaussianBlur(crop.max(2).astype('f4') / 255, (0, 0), 1.2); cl = K.mat(tex=cv2.resize(crop, None, fx=2.2, fy=2.2, interpolation=cv2.INTER_CUBIC), rough=.85, normal=nmap(cv2.resize(L, None, fx=2.2, fy=2.2), 5))
    crease = lambda x, y: 1 - .22 * np.exp(-((y - f((0, 395))[0][1]) / .28) ** 2) + .03 * np.sin(9 * y + 3 * x) * np.sin(4 * x)
    for o, c in ((lob, (300, 385)), (rob, (508, 385))):
        p = A(f(*o)); p = p if np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]) > 0 else p[::-1]; p = spline(np.vstack([p, p[:1]]), 90)[:-1]; K.pillow(p, 2.3, cl, p=2.2, q=.55, c=f(c)[0], box=bx, bump=crease, rings=24, shrink=.94)
    K.lathe(fil([(.2, f((0, 340))[0][1]), (.34, f((0, 350))[0][1]), (.27, f((0, 395))[0][1]), (.34, f((0, 440))[0][1]), (.2, f((0, 450))[0][1])], .1), K.mat('#1c1b1d', rough=.85), n=32)
    h = H(.0725, *f((402, 172))[0], 1.0); K.sweep(np.c_[h, 0 * t], rrect(.3, .3, .1, k=3), m, (0, 0, 1), True); K.lathe(fil([(.1, 7.75), (.2, 7.7), (.24, 7.35), (.24, 7.0), (.12, 6.9)], .05), m, n=28); K.ring((0, 6.45, 0), (.24, .5), .075, m); K.ring((0, 3.38, 0), (.2, .42), .065, m); K.ring((0, 2.85, 0), .2, .07, m, 'yz')
    K.pillow(H(.0855, *f((412, 588))[0], 1.12), 1.35, gm, p=2, q=.55, rings=26); return K
def badge(P):                                                       # бейдж зі стрічкою
    K = Kit(); s = 40.; im = P(3); F = rect(im, [(194, 63), (633, 63), (633, 773), (194, 773)], 878, 1420); B = rect(P(2), [(243, 470), (428, 470), (427, 777), (238, 777)], 878, 1420); W, H = 7., 11.3; org = K.mat('#f98a17', rough=.45); blk = K.mat('#1b1b1d', rough=.4)
    F[1290:, :60] = F[1250, 40]
    K.prism(rrect(W, H, .85, 0, H / 2), -.22, .22, .1, K.mat(tex=F, dim=.86, rough=.4), K.mat(tex=B, dim=.9, rough=.4), org, hole=rrect(1.62, .42, .2, 0, H - .74, 4))
    y = H - .74; K.ring((0, y + .45, 0), (.38, .62), .09, blk, 'yz'); K.lathe(fil([(.12, y + 1.5), (.26, y + 1.45), (.26, y + 1.1), (.14, y + 1.0)], .05), blk, n=24); K.ring((0, y + 2.1, 0), (1.0, .72), .08, blk)
    i1 = P(1); t = rect(i1, [(509, 104), (526, 104), (544, 402), (505, 402)], 160, 1070); c = y + 2.75
    p = spline([(0, c, .1), (0, c + 1.6, .12), (-.9, c + 4, .5), (-2.6, c + 9, 1), (-3.0, c + 13, .8), (-1.9, c + 16.3, .3), (0, c + 17.4, 0), (1.9, c + 16.3, -.3), (3.0, c + 13, -.8), (2.6, c + 9, -1), (.9, c + 4, -.5), (0, c + 1.6, -.12), (0, c, -.1)], 160); tt = cv2.resize(np.vstack([t, t, t]), (128, 2048)); wd = np.c_[np.cos(np.linspace(0, np.pi, 160)), 0 * p[:, 0], .9 * np.sin(np.linspace(0, np.pi, 160)) + .05]
    K.ribbon(p, 1.8, .09, K.mat(tex=tt, dim=.95, rough=.7), wd); K.box((0, c + 1.15, 0), (2.3, 1.15, .5), .1, blk); return K
GOODS = {'23': penal, '27': bottle, '54': mug, '6': lunch, '52': bag, '58': markers, '53': timer, '50': refill, '33': ball, '31': gel, '29': portfolio, '17': clipfolder, '13': ringfolder, '12': bin_, '10': erasers, '4': display, '3': charm, '1': badge}
for k in sys.argv[3:] or GOODS:
    GOODS[k](lambda n: load(f'{SRC}/{k}/{n}.webp')).save(f'{OUT}/{k}.glb', TILT if k in ('50', '33', '31') else None); print(k, os.path.getsize(f'{OUT}/{k}.glb') // 1024, 'КБ', flush=True)
