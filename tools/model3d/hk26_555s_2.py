import sys, numpy as np, cv2
from scipy.interpolate import splprep, splev, PchipInterpolator, interp1d
from scipy.spatial import Delaunay
from glb import Glb
P = sys.argv[1]; K = 39.7  # точок (фото 1600 px) на сантиметр
ph = {k: cv2.resize(cv2.imread(f'{P}/p{k}.png'), (1600, 1600), interpolation=cv2.INTER_LANCZOS4) for k in (1, 4, 6, 7, 8)}
g = Glb(); A = np.array
# ---------- контури ----------
NT = 241; TH = np.linspace(0, 2 * np.pi, NT); C = A([0, 17.5])
def polar(pts):
    pts = A(pts, float); tck, _ = splprep(np.vstack([pts, pts[:1]]).T, s=.15, per=1); d = A(splev(np.linspace(0, 1, 4000), tck)).T - C
    a = np.arctan2(d[:, 0], d[:, 1]) % (2 * np.pi); o = np.argsort(a); a, r = a[o], np.hypot(*d.T)[o]   # кут від верху за годинниковою (до +x)
    return np.interp(TH, np.r_[a - 2 * np.pi, a, a + 2 * np.pi], np.r_[r, r, r])
def mirror(half): return half + [(-x, y) for x, y in half[::-1] if abs(x) > .01]
b7 = lambda x, y: ((x - 806) / K, (1585 - y) / K)
back_out = mirror([b7(*p) for p in [(806, 152), (900, 158), (1000, 172), (1100, 203), (1170, 242), (1230, 294), (1285, 364), (1320, 435), (1340, 510), (1352, 610), (1357, 750), (1360, 900), (1362, 1050), (1362, 1200), (1356, 1340), (1338, 1420), (1300, 1485), (1240, 1533), (1150, 1565), (1000, 1580), (806, 1585)]])
back_in = mirror([b7(*p) for p in [(806, 184), (900, 188), (1000, 202), (1090, 228), (1160, 264), (1215, 312), (1262, 380), (1297, 460), (1315, 560), (1322, 700), (1325, 900), (1327, 1100), (1328, 1300), (1318, 1430), (1288, 1500), (1230, 1542), (1150, 1558), (1000, 1566), (806, 1570)]])
f1 = lambda x, y: ((x - 653) / 39.9, .7 + (1583 - y) / 39.9)
front_px = [f1(*p) for p in [(650, 236), (800, 238), (920, 255), (1010, 290), (1070, 340), (1115, 410), (1147, 500), (1178, 650), (1203, 850), (1222, 1080), (1230, 1250), (1226, 1370), (1204, 1450), (1160, 1512), (1080, 1552), (900, 1575), (650, 1581), (400, 1570), (250, 1543), (150, 1488), (97, 1400), (80, 1280), (102, 1000), (127, 780), (152, 590), (177, 450), (210, 370), (265, 310), (340, 268), (420, 248), (520, 238)]]
Rb, Rbi, Rfp = polar(back_out), polar(back_in), polar(front_px)
Rf = (Rfp + Rfp[::-1]) / 2                                   # модель симетрична, фото — ні
ring = lambda R, k=1: C + (R * k)[:, None] * np.c_[np.sin(TH), np.cos(TH)]
zb = lambda y: np.interp(y, [0, 36], [-8.3, -7.4])
zf = PchipInterpolator([0, 3.4, 9.7, 19.8, 29.8, 34, 37], [7.4, 7.4, 7.0, 5.9, 4.7, 4.0, 3.6])
def grid(n, m, flip=False, wrap=False):
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing='ij'); a = (i * m + j).ravel(); q = np.c_[a, a + 1, a + m, a + 1, a + m + 1, a + m]
    f = q.reshape(-1, 3); return f[:, ::-1] if flip else f
def smooth(x, a, b): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def nmap(h, k):  # карта висот → карта нормалей
    gx, gy = cv2.Sobel(h, cv2.CV_32F, 1, 0) * k, cv2.Sobel(h, cv2.CV_32F, 0, 1) * k; n = np.dstack([-gx, gy, np.ones_like(h)]); n /= np.linalg.norm(n, axis=2, keepdims=True); return cv2.resize(((n[..., ::-1] * .5 + .5) * 255).astype('u1'), None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
lum = lambda im: cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype('f4') / 255
detail = lambda im, s=6: lum(im) - cv2.GaussianBlur(lum(im), (0, 0), s)
def poly(pts, soft=0, size=1600): m = np.zeros((size, size), 'u1'); cv2.fillPoly(m, [A(pts, 'i4')], 255); return cv2.GaussianBlur(m, (0, 0), soft) if soft else m
def unshade(im, s, k):  # прибрати частину студійних тіней: світло дає сам 3D-перегляд
    l = cv2.GaussianBlur(lum(im), (0, 0), s); return np.clip(im * (1 + k * (np.median(l) / np.maximum(l, .2) - 1))[..., None], 0, 255).astype('u1')
# ---------- передня панель ----------
F = ph[1]
bow = [(800, 215), (850, 197), (905, 200), (950, 232), (970, 280), (968, 318), (1010, 315), (1060, 340), (1095, 385), (1100, 430), (1080, 475), (1035, 508), (985, 512), (935, 492), (908, 455), (905, 415), (915, 378), (880, 398), (835, 402), (790, 380), (766, 340), (765, 290), (775, 245)]
chain = [(335, 262), (410, 262), (408, 360), (400, 420), (445, 425), (445, 480), (400, 490), (402, 555), (392, 610), (400, 655), (445, 655), (445, 720), (340, 742), (300, 715), (305, 665), (330, 650), (315, 625), (345, 595), (335, 560), (330, 485), (280, 470), (285, 420), (345, 420), (345, 340)]
gc = np.full((1600, 1600), cv2.GC_BGD, 'u1'); gc[poly([(610, 850), (690, 822), (780, 885), (880, 822), (945, 850), (1000, 960), (1030, 1040), (1010, 1150), (930, 1180), (925, 1320), (780, 1350), (630, 1320), (625, 1200), (570, 1175), (530, 1070), (590, 1000)]) > 0] = cv2.GC_PR_FGD
gc[poly([(650, 870), (780, 900), (910, 870), (960, 1050), (900, 1140), (880, 1290), (670, 1290), (700, 1180), (620, 1100)]) > 0] = cv2.GC_FGD
cv2.grabCut(F[800:1380, 500:1060], (sub := gc[800:1380, 500:1060].copy()), None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
kitty = np.zeros((1600, 1600), 'u1'); kitty[800:1380, 500:1060] = np.isin(sub, (1, 3)) * 255; kitty = cv2.morphologyEx(cv2.morphologyEx(kitty, cv2.MORPH_CLOSE, np.ones((13, 13))), cv2.MORPH_OPEN, np.ones((7, 7)))
n_, lab, st, _ = cv2.connectedComponentsWithStats(kitty); kitty = (lab == 1 + st[1:, 4].argmax()).astype('u1') * 255
label = poly([(541, 398), (775, 398), (770, 557), (541, 557)])
hide = cv2.dilate(cv2.bitwise_or(poly(bow), poly(chain)), np.ones((19, 19)))
def heal(im, mask, r=7): s = 2; q = cv2.inpaint(cv2.resize(im, None, fx=1/s, fy=1/s, interpolation=cv2.INTER_AREA), cv2.resize(mask, None, fx=1/s, fy=1/s, interpolation=cv2.INTER_NEAREST), r, cv2.INPAINT_TELEA); q = cv2.resize(q, (im.shape[1], im.shape[0])); a = cv2.GaussianBlur(mask, (0, 0), 3)[..., None] / 255; return (im * (1 - a) + q * a).astype('u1')
def clone(im, mask, dy):
    ys, xs = np.where(mask); a, b, c, d = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1; src = np.zeros_like(im); src[a:b, c:d] = im[a + dy:b + dy, c:d]
    return cv2.seamlessClone(src, im, mask, (int((c + d - 1) // 2), int((a + b - 1) // 2)), cv2.NORMAL_CLONE)
big = lambda m, k=21: cv2.dilate(m, np.ones((k, k))); inner = poly([(int(653 + x * 39.9), int(1583 - (y - .7) * 39.9)) for x, y in ring(Rfp, .985)])
clean = F.copy(); c1 = big(poly(chain)) & inner; c2 = c1.copy(); c1[560:] = 0; c2[:560] = 0; bm = big(poly(bow)) & inner
clean = clone(clean, c2, 240); clean = clone(clean, c1, 490)
hole = big(poly(bow)); by, bx = np.where(hole); src = clean.copy(); src[by, bx] = clean[by + 305, np.minimum(bx, 1090)]
soft = cv2.GaussianBlur(hole, (0, 0), 6)[..., None] / 255.; tone = cv2.GaussianBlur(clean, (0, 0), 30)[330, 720].astype(float) - cv2.GaussianBlur(clean, (0, 0), 30)[650, 900]
clean = np.clip(clean * (1 - soft) + (src + tone * .6 * (hole > 0)[..., None]) * soft, 0, 255).astype('u1')
hf = detail(clean, 5) * .9
t_front = g.image(clean[:, :1300], 86); DIM = (.74,) * 3; m_front = g.material(t_front, DIM, rough=.8, normal=g.image(nmap(hf[:, :1300], 3.0), 78), nscale=.5)
t_photo = g.image(F[:, :1160], 86)                 # бант, вушка, аплікація
def dome(r): return 2.35 * (1 - r ** 3.2) ** .55
def front_z(x, y):
    d = np.c_[np.ravel(x), np.ravel(y)] - C; r = np.hypot(*d.T) / np.interp(np.arctan2(d[:, 0], d[:, 1]) % (2 * np.pi), TH, Rf); return zf(np.ravel(y)) + dome(np.clip(r, 0, 1))
rr = np.r_[np.linspace(0, .75, 26), .75 + .25 * np.sin(np.linspace(0, np.pi / 2, 26)[1:])]
def to_uv1(x, y): return np.c_[(653 + x * 39.9) / 1300, (1583 - (y - .7) * 39.9) / 1600]
v, uv = [], []
for r in rr:
    p = ring(Rf, r); q = ring(Rfp, r * .984); v.append(np.c_[p, zf(p[:, 1]) + dome(min(r, 1))]); uv.append(to_uv1(*q.T))
g.mesh(np.vstack(v), grid(len(rr), NT), np.vstack(uv), m_front)
fshift = lambda x, y: np.interp(np.arctan2(x, y - C[1]) % (2 * np.pi), TH, Rf / Rfp)  # фото → модель
def decal(mask, H, tex, mat, inflate=None, step=.35, both=None):
    """Накладка за маскою на фото 1: плоска товщиною H або надута (inflate = радіус, см)."""
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); c = max(cs, key=len)[:, 0].astype(float)
    k = max(6, int(step * 39.9 * .6)); c = np.c_[[np.convolve(np.r_[a[-4:], a, a[:4]], np.ones(9) / 9, 'valid') for a in c.T]].T[::k]
    xs = np.arange(0, 1600, step * 39.9); ins = A([(x, y) for x in xs for y in xs if cv2.pointPolygonTest(c.astype('f4'), (float(x), float(y)), True) > k * .7]).reshape(-1, 2)
    pts = np.vstack([c, ins]); n = len(c); f = Delaunay(pts).simplices
    f = f[[cv2.pointPolygonTest(c.astype('f4'), tuple(map(float, pts[t].mean(0))), False) > 0 for t in f]]
    dist = A([max(0, cv2.pointPolygonTest(c.astype('f4'), tuple(map(float, q)), True)) for q in pts]) / 39.9
    x, y = (pts[:, 0] - 653) / 39.9, .7 + (1583 - pts[:, 1]) / 39.9; s = fshift(x, y); X, Y = x * s, C[1] + (y - C[1]) * s
    e1, e2 = pts[f[:, 1]] - pts[f[:, 0]], pts[f[:, 2]] - pts[f[:, 0]]; neg = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0] > 0; f[neg] = f[neg][:, ::-1]   # y фото вниз
    u = pts / A(tex); up = H * np.sqrt(1 - (1 - np.clip(dist / inflate, 0, 1)) ** 2) if inflate else np.full(len(pts), H)
    if both is not None:                                        # окремий надутий предмет (вушка)
        g.mesh(np.c_[X, Y, both + up], f, u, mat); g.mesh(np.c_[X, Y, both - up], f[:, ::-1], u, mat); return
    base = front_z(X, Y); g.mesh(np.c_[X, Y, base + up], f, u, mat)
    w = np.arange(n); nx = (w + 1) % n; V = np.vstack([np.c_[X, Y, base + up][:n], np.c_[X, Y, base - .15][:n]])
    g.mesh(V, np.vstack([np.c_[w, w + n, nx], np.c_[nx, w + n, nx + n]]), np.vstack([u[:n]] * 2), dbl)
photo = g.material(t_photo, (.78,) * 3, rough=.9); dbl = g.material(t_photo, (.78,) * 3, rough=.9, double=True); TX = (1160, 1600)
decal(kitty, .2, TX, photo); decal(label, .16, TX, photo, step=.6)
decal(poly(bow), 2.0, TX, photo, inflate=1.9, step=.28)
ear = poly([(200, 330), (196, 270), (215, 210), (262, 172), (320, 166), (385, 178), (425, 210), (440, 245), (400, 262), (330, 278), (260, 320), (215, 362)])
ez = float(zf(33)) - .75
E1 = heal(F, cv2.dilate(poly(chain), np.ones((9, 9))))[140:400, 170:470]; te = g.image(E1, 90); me = g.material(te, DIM, rough=1)
for sgn in (1, -1):                                             # вушка: надуті диски, малюнок із лівого
    a, rad = np.meshgrid(np.linspace(0, 2 * np.pi, 49), np.linspace(0, 1, 13)); ex, ey = 3.0 * rad * np.cos(a), 2.75 * rad * np.sin(a); up = 1.15 * np.sqrt(np.maximum(0, 1 - rad ** 2.4)) - .25 * np.exp(-(rad * 3) ** 2)
    u = np.c_[(318 + ex.ravel() * 35 - 170) / 300, (236 - np.abs(ey.ravel()) * 23 - 140) / 260]; u = np.clip(u, .02, .98)
    for side in (1, -1): g.mesh(np.c_[sgn * (ex.ravel() - 8.35), ey.ravel() + 33.0, ez + side * up.ravel()], grid(13, 49, flip=(side * sgn) > 0), u, me)
# брелок: вирізаний із фото ланцюжок + об'ємні вишні
cm = np.full((1600, 1600), cv2.GC_BGD, 'u1'); cm[poly(chain) > 0] = cv2.GC_PR_BGD
fl = cv2.medianBlur(F, 41) if False else cv2.GaussianBlur(clean, (0, 0), 12); diff = np.abs(F.astype(int) - fl).sum(2); cm[(poly(chain) > 0) & (diff > 75)] = cv2.GC_FGD
y0, y1, x0, x1 = 250, 680, 270, 460; al = (cv2.GaussianBlur(((cm == 1) * 255).astype('u1'), (0, 0), 1.6) > 95).astype('u1') * 255; al = cv2.morphologyEx(al, cv2.MORPH_CLOSE, np.ones((5, 5)))
cut = np.dstack([F, al])[y0:y1, x0:x1]; mk = g.material(g.image(cut), (.85,) * 3, rough=.4, metal=.3, mask=True, double=True)
py, px = np.mgrid[y0:y1:24j, x0:x1:10j]; x, y = (px.ravel() - 653) / 39.9, .7 + (1583 - py.ravel()) / 39.9; s = fshift(x, y); X, Y = x * s, C[1] + (y - C[1]) * s
g.mesh(np.c_[X, Y, front_z(X, Y) + .42], grid(24, 10, flip=True), np.c_[(px.ravel() - x0) / (x1 - x0), (py.ravel() - y0) / (y1 - y0)], mk)
def sphere(c, r, mat): a, b = np.meshgrid(np.linspace(0, 2 * np.pi, 33), np.linspace(0, np.pi, 17)); g.mesh(np.c_[(np.sin(b) * np.sin(a)).ravel() * r + c[0], (np.cos(b)).ravel() * r + c[1], (np.sin(b) * np.cos(a)).ravel() * r + c[2]], grid(17, 33, flip=True), None, mat)
cherry = g.material(color=(.80, .16, .24), rough=.12)
for cx, cy in ((341, 703), (404, 690)): x, y = (cx - 653) / 39.9, .7 + (1583 - cy) / 39.9; s = fshift(x, y); X, Y = x * s, C[1] + (y - C[1]) * s; sphere((X, Y, front_z(X, Y)[0] + .85), .78, cherry)
# ---------- бокова стрічка ----------
S4 = ph[4]; pullers = cv2.bitwise_or(poly([(712, 208), (745, 222), (742, 262), (735, 300), (735, 415), (690, 418), (692, 300), (650, 302), (650, 280), (700, 222)]), poly([(1085, 312), (1105, 335), (1115, 372), (1108, 450), (1092, 545), (1045, 538), (1062, 440), (1062, 395), (1010, 452), (980, 445), (985, 425), (1060, 335)]))
SC = heal(S4, cv2.dilate(pullers, np.ones((13, 13))), 9)
NB = 384; LP = 3072; M = 31
arc = lambda q: np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
mid = ring((Rb + Rf) / 2); half = NT // 2                            # θ: 0 верх → 180 (+x бік) → низ
L = arc(mid[:half + 1]); ym = mid[:half + 1, 1]; Lh = L[-1]
r0 = (1585 - 560) / K; i0 = np.argmin(np.abs(ym - r0)[:80]); l0 = L[i0]
v_of = lambda l: 560 + (l - l0) * K                               # рядок фото 4 уздовж дуги
H = LP // 2; ls = (np.arange(H) + .5) / H * Lh; vr = v_of(ls); yy = np.interp(ls, L, ym)
low = vr > 1330; vr = np.where(low, 1585 - yy * K, vr); kbl = np.argmax(low); vr[:kbl] = np.interp(np.arange(kbl), [0, kbl - 380, kbl], [vr[0], vr[kbl - 380], vr[kbl]])
ws = (np.arange(NB) + .5) / NB
colb = lambda r: np.interp(r, [150, 700, 1400, 1580], [668, 648, 632, 636]); colf = lambda r: np.interp(r, [190, 400, 800, 1200, 1450, 1580], [1108, 1140, 1194, 1238, 1253, 1240])
def strip(img, rows): return cv2.remap(img, (colb(rows)[:, None] + (colf(rows) - colb(rows))[:, None] * ws).astype('f4'), np.repeat(rows[:, None], NB, 1).astype('f4'), cv2.INTER_CUBIC)
lo, hi = 562., 850.; per = hi - lo; ph_ = np.abs((vr - lo) % (2 * per)); pp = lo + np.where(ph_ > per, 2 * per - ph_, ph_)
cl_dir = strip(S4, np.clip(vr, 0, 1545)); cl_mir = strip(S4, np.where(vr < hi, pp, vr).clip(0, 1545)); pz = strip(cv2.GaussianBlur(cv2.dilate(pullers, np.ones((25, 25))), (0, 0), 5), np.clip(vr, 0, 1599))[..., None] / 255.
k = smooth(vr, 300, 350)[:, None, None] * (1 - pz); clean4 = cl_mir * (1 - k) + cl_dir * k
pm = strip(cv2.GaussianBlur(cv2.dilate(pullers, np.ones((5, 5))), (0, 0), 2), np.clip(vr, 0, 1599))[..., None] / 255.; left = clean4 * (1 - pm) + strip(S4, np.clip(vr, 0, 1545)) * pm
right = clean4.copy(); a = np.argmin(np.abs(vr - 1172)); b = np.argmin(np.abs(vr - 1330)); wa, wb = [int(np.interp(c, [colb(1250), colf(1250)], [0, NB])) for c in (852, 1006)]; right[a:b, wa:wb] = right[a:b, wa:wb][:, ::-1]
# низ: чорне дно з ніжками (фото 8)
B8 = ph[8]; quad = A([[330, 765], [1490, 300], [1455, 905], [335, 1405]], 'f4')
bot = cv2.warpPerspective(B8, cv2.getPerspectiveTransform(quad, A([[1200, 0], [0, 0], [0, 560], [1200, 560]], 'f4')), (1200, 560))
def paint_bottom(tx):
    lb = np.interp(.95, yy[::-1], ls[::-1])
    for i in np.where(yy < 1.6)[0]:
        x = np.interp(ls[i], L, mid[:half + 1, 0]); w0 = int(.17 * NB); d = smooth(ls[i], lb - .12, lb + .12)
        if d <= 0: continue
        col = cv2.resize(bot[:, int(np.clip(600 + x / 14.2 * 590, 0, 1199))][:, None][::-1], (1, NB - w0))[:, 0]
        tx[i, w0:] = tx[i, w0:] * (1 - d) + col * d
        tx[i, :w0] = tx[i, :w0] * (1 - d) + strip(SC, A([1500.]))[0, :w0] * d
    return tx
band = np.vstack([paint_bottom(right), paint_bottom(left)[::-1]]); band = np.clip(band, 0, 255).astype('u1')
mband = g.material(g.image(band, 86), (.9,) * 3, rough=.82, normal=g.image(nmap(detail(band, 4), 2.4), 78), nscale=.6)
def section(w):
    p = ring(Rb * (1 - w) + Rf * w); y = p[:, 1]; side = np.abs(np.sin(TH))
    pocket = 1.25 * smooth(y, 1.2, 5) * (1 - smooth(y, 15.5, 18.2)) * smooth(side, .55, .85) * np.sin(np.clip((w - .17) / .66, 0, 1) * np.pi) ** .6
    seam = -.18 * np.exp(-((w - .19) / .03) ** 2)
    d = np.c_[np.sin(TH), np.cos(TH)]; d[:, 1] *= .3 * (y < 10) + (y >= 10); p = p + d * (pocket + seam)[:, None]
    return np.c_[p, zb(y) * (1 - w) + zf(y) * w]
W = np.linspace(0, 1, M); V = np.vstack([section(w) for w in W]); Lm = np.r_[L / Lh / 2, 1 - L[::-1][1:] / Lh / 2]
g.mesh(V, grid(M, NT, flip=True), np.vstack([np.c_[np.full(NT, w), Lm] for w in W]), mband)
def tube(path, r, mat, uvf=None, k=12):
    t = np.gradient(path, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); n1 = np.cross(t, [0, 0, 1.]); n1 /= np.linalg.norm(n1, axis=1, keepdims=True); n2 = np.cross(t, n1); a = np.linspace(0, 2 * np.pi, k + 1)
    g.mesh((path[:, None] + r * (np.cos(a)[None, :, None] * n1[:, None] + np.sin(a)[None, :, None] * n2[:, None])).reshape(-1, 3), grid(len(path), k + 1), None, mat)
rgb = lambda *c: (A(c) / 255.) ** 2.2
q = section(1.); tube(q, .2, g.material(color=rgb(140, 144, 154), rough=.55)); q = section(0.); tube(q, .2, g.material(color=rgb(222, 182, 205), rough=.8))
q = section(.17); tube(q, .13, g.material(color=rgb(222, 182, 205), rough=.8))
# ---------- спинка ----------
BK = ph[7]; lp = [(395, 305), (480, 420), (570, 540), (636, 690), (643, 800), (610, 960), (540, 1080), (482, 1200), (465, 1400), (465, 1552), (340, 1550), (290, 1470), (282, 1300), (290, 1150), (345, 1000), (385, 860), (378, 740), (300, 590), (300, 470), (335, 375)]
rp = [(1612 - x, y) for x, y in lp]; cp = [(580, 1562), (578, 1350), (620, 1270), (700, 1225), (806, 1212), (910, 1225), (992, 1270), (1022, 1350), (1022, 1562)]
hb = np.zeros((1600, 1600), 'f4')
for p, top, R in ((lp, 2.5, 2.6), (rp, 2.5, 2.6), (cp, 2.0, 2.4)):
    m = poly(p); m[1555:] = 0; dt = cv2.distanceTransform(m, cv2.DIST_L2, 5) / K; hb = np.maximum(hb, top * np.sqrt(1 - (1 - np.clip(dt / R, 0, 1)) ** 2) * (.45 + .55 * smooth(np.arange(1600), 300, 700))[:, None])
hb = cv2.GaussianBlur(hb, (0, 0), 7) + .16 * poly([(572, 405), (806, 298), (1046, 405), (850, 562), (806, 570), (760, 562)], 4) / 255
strapmask = cv2.bitwise_or(poly([(370, 150), (600, 60), (735, 190), (450, 252), (400, 250)]), poly([(1242, 150), (1012, 60), (878, 190), (1165, 252), (1212, 250)])); BC = heal(BK, cv2.dilate(strapmask, np.ones((7, 7))))
mback = g.material(g.image(BC[:, 200:1412], 90), rough=.88, normal=g.image(nmap(detail(BC, 4)[:, 200:1412], 2.6), 78), nscale=.6)
rr = np.linspace(0, 1, 90); v, uv = [], []
for r in rr:
    p = ring(Rb, r); q = ring(Rbi, r); col, row = 806 + q[:, 0] * K, 1585 - q[:, 1] * K        # col — у модельних осях; на фото ззаду ліво/право навпаки
    h = cv2.remap(hb, (1612 - col)[None].astype('f4'), row[None].astype('f4'), cv2.INTER_LINEAR)[0] * (1 - smooth(r, .9, .99))
    v.append(np.c_[p, zb(p[:, 1]) - .5 * (1 - r ** 4) - h]); uv.append(np.c_[(1612 - col - 200) / 1212, row / 1600])
g.mesh(np.vstack(v), grid(90, NT, flip=True), np.vstack(uv), mback)
# ---------- лямки (фото 6) ----------
PB = ph[6]; t6 = g.image(cv2.resize(PB[:, 280:1340], (1060, 1600)), 90); m6 = g.material(t6, rough=.9); pad = BK[620:1060, 410:600]; tp = g.image(cv2.resize(np.vstack([pad, pad[::-1]]), (256, 1024)), 88); mp = g.material(tp, rough=.95)
y6 = lambda r: 35.4 - (r - 195) / 1390 * 35.0; x6 = lambda c: -(c - 808) / 39.0
zs = PchipInterpolator([.3, 4, 9.7, 14.7, 19.7, 24.7, 29.3, 32.6, 35.4], [-14.1, -13.8, -13.5, -13.4, -13.0, -12.3, -11.0, -9.3, -7.3])
rows = [195, 240, 300, 400, 500, 600, 800, 900, 1000, 1080, 1160, 1240, 1320, 1400, 1470, 1530, 1585]
Lx = [515, 487, 468, 448, 437, 431, 429, 433, 440, 440, 428, 402, 366, 326, 306, 312, 345]; Rx = [728, 715, 705, 690, 675, 662, 662, 665, 660, 652, 634, 606, 574, 540, 505, 468, 430]
Lx2 = [890, 903, 918, 935, 948, 952, 948, 943, 948, 958, 975, 1000, 1034, 1072, 1112, 1150, 1185]; Rx2 = [1108, 1125, 1145, 1163, 1172, 1175, 1175, 1172, 1168, 1170, 1184, 1212, 1250, 1290, 1312, 1306, 1272]
def slab(lx, rx, thick=.95):
    r = np.linspace(195, 1583, 80); a, b = PchipInterpolator(rows, lx)(r), PchipInterpolator(rows, rx)(r); k = np.linspace(0, 1, 15); edge = np.sqrt(1 - np.abs(2 * k - 1) ** 5); y = y6(r); z = zs(y)
    col = a[:, None] + (b - a)[:, None] * (.012 + .976 * k); X = x6(col); Y = np.repeat(y[:, None], 15, 1); Z = z[:, None] - thick / 2 * edge
    u = np.c_[(col.ravel() - 280) / 1060, np.repeat(r, 15) / 1600]; g.mesh(np.c_[X.ravel(), Y.ravel(), Z.ravel()], grid(80, 15, flip=True), u, m6)
    Z2 = z[:, None] + thick / 2 * edge; g.mesh(np.c_[X.ravel(), Y.ravel(), Z2.ravel()], grid(80, 15), np.c_[np.tile(k, 80), np.repeat(np.linspace(0, 1, 80), 15)], mp)
slab(Lx, Rx); slab(Lx2, Rx2)
def ribbon(c, wdir, w, uvbox, mat, n=40, thick=.12):
    c = A(c, float); tck, _ = splprep(c.T, s=0, k=min(3, len(c) - 1)); p = A(splev(np.linspace(0, 1, n), tck)).T; wd = A(wdir, float); wd = wd if wd.ndim == 2 else np.repeat(wd[None], n, 0); wd = A([np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(wd)), wd[:, k]) for k in range(3)]).T; wd /= np.linalg.norm(wd, axis=1, keepdims=True)
    t = np.gradient(p, axis=0); nn = np.cross(t, wd); nn /= np.linalg.norm(nn, axis=1, keepdims=True); u0, v0, u1, v1 = uvbox; s = np.linspace(0, 1, n)
    for sg in (1, -1): g.mesh(np.stack([p - wd * w / 2 + nn * sg * thick / 2, p + wd * w / 2 + nn * sg * thick / 2], 1).reshape(-1, 3), grid(n, 2, flip=sg < 0), np.stack([np.c_[u0 + (u1 - u0) * s, np.full(n, v0)], np.c_[u0 + (u1 - u0) * s, np.full(n, v1)]], 1).reshape(-1, 2), mat)
# тасьма: смужка з фото 4 (рівна ділянка стропи)
web = cv2.warpPerspective(PB, cv2.getPerspectiveTransform(A([[470, 1215], [575, 1215], [510, 1370], [405, 1370]], 'f4'), A([[0, 0], [0, 127], [255, 127], [255, 0]], 'f4')), (256, 128)); web = np.hstack([web, web[:, ::-1]] * 2); mw = g.material(g.image(web, 90), rough=.9, double=True)
for s in (1, -1):
    ribbon([(s * 11.6, 1.6, -13.6), (s * 12.4, 4.2, -12.6), (s * 13.3, 6.6, -10.6), (s * 13.9, 8.0, -8.2)], (0, .8, .6), 2.6, (0, 0, 1, 1), mw)
    ribbon([(s * 11.4, 1.3, -13.7), (s * 11.2, -.0, -14.9), (s * 11.3, 1.2, -15.6)], (1, 0, 0), 2.2, (0, 0, .4, 1), mw)
ribbon([(5.4, 35.5, -7.4), (4.9, 33.4, -9.8), (2.9, 30.6, -12.6), (0, 29.7, -13.6), (-2.9, 30.6, -12.6), (-4.9, 33.4, -9.8), (-5.4, 35.5, -7.4)], (0, .55, .8), 1.5, (0, 0, 1, 1), mw, 60)
# нагрудний ремінь
chest = poly([(505, 1110), (560, 1098), (625, 1100), (690, 1140), (725, 1148), (850, 1143), (930, 1122), (1010, 1118), (1040, 1100), (1130, 1098), (1145, 1110), (1140, 1190), (1040, 1198), (1010, 1215), (900, 1222), (850, 1240), (825, 1262), (720, 1262), (650, 1250), (640, 1200), (610, 1198), (510, 1190)])
cx, cy = slice(500, 1150), slice(1090, 1270); mc = g.material(g.image(np.dstack([PB, chest])[cy, cx]), rough=.8, mask=True, double=True)
for off in (0, .22, .44):
    px = np.linspace(500, 1150, 40); py = np.linspace(1090, 1270, 6); X = x6(px); e = np.abs(X) / 8.8; Zc = -14.35 - .45 * (1 - e ** 2)
    g.mesh(np.stack([np.c_[X, np.full(40, y6(p)), Zc + off] for p in py]).reshape(-1, 3), grid(6, 40, flip=True), np.stack([np.c_[(px - 500) / 650, np.full(40, (p - 1090) / 180)] for p in py]).reshape(-1, 2), mc)
# ---------- ручка ----------
cloth = S4[330:860, 790:1040]; tc = g.image(cv2.resize(np.vstack([cloth, cloth[::-1]]), (256, 1024)), 90); mh = g.material(tc, (.8,) * 3, rough=.85)
a = np.linspace(-1.28, 1.28, 60) * np.pi / 2 * .84; hx = 7.0 * np.sin(a) / np.sin(a[-1]); hy = 34.0 + 5.6 * (np.cos(a) - np.cos(a[-1])) / (1 - np.cos(a[-1])); hz = -.7 + .26 * (hy - 34)
path = np.c_[hx, hy, hz]; t = np.gradient(path, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); wd = np.tile(A([0, -.0, 1.]), (60, 1)); wd -= (wd * t).sum(1)[:, None] * t; wd /= np.linalg.norm(wd, axis=1, keepdims=True); nn = np.cross(wd, t)
if nn[30, 1] < 0: nn = -nn
al = np.linspace(0, 2 * np.pi, 33); se = lambda c, p: np.sign(c) * np.abs(c) ** p; hw = 2.0 + .5 * np.abs(np.linspace(-1, 1, 60)) ** 4
for lo_, hi_, mt in ((0, 17, mh), (16, 33, mp)):
    aa = al[lo_:hi_]; Q = path[:, None] + wd[:, None] * (hw[:, None] * se(np.cos(aa), .6))[..., None] + nn[:, None] * (.85 * se(np.sin(aa), .8))[None, :, None]
    g.mesh(Q.reshape(-1, 3), grid(60, len(aa), flip=True), np.stack([np.c_[np.linspace(.02, .98, len(aa)), np.full(len(aa), .02 + .96 * i / 59)] for i in range(60)]).reshape(-1, 2), mt)
print('вершин', sum(a['count'] for a in g.acc if a['type'] == 'VEC2'), 'картинки, КБ', sum(g.views[i['bufferView']]['byteLength'] for i in g.img) // 1024, [g.views[i['bufferView']]['byteLength'] // 1024 for i in g.img], 'всього', len(g.bin) // 1024); g.save(sys.argv[2])
# cv2.imwrite('dbg.png', np.hstack([cv2.resize(clean, (800, 800)), cv2.resize(cv2.cvtColor(kitty, cv2.COLOR_GRAY2BGR), (800, 800)), cv2.resize(band[:, :], (200, 800)), cv2.resize((hb / 3 * 255).clip(0, 255).astype('u1')[..., None].repeat(3, 2), (800, 800)), cv2.resize(BC, (800, 800))]))
