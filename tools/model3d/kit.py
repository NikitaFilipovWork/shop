"""Деталі, з яких складаються моделі: тіла обертання, призми, стрічки, «подушки», наліпки з фото. Сантиметри, y — вгору, z — до глядача."""
import numpy as np, cv2
from glb import Glb
A = np.array; TAU = 2 * np.pi; GAIN = .8   # світло в перегляді яскраве: без цього світлі товари вибілені
def lin(c):
    c = A([int(c[i:i + 2], 16) for i in (1, 3, 5)]) / 255 if isinstance(c, str) else A(c, float); return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
def fil(pts, r, closed=False, k=6):
    """Заокруглити кути ламаної; r — число або список радіусів."""
    p = A(pts, float); n = len(p); r = np.broadcast_to(r, n); out = []
    for i in range(n):
        if (not closed and i in (0, n - 1)) or r[i] <= 0: out.append(p[i][None]); continue
        a, b, c = p[i - 1], p[i], p[(i + 1) % n]; la, lc = np.linalg.norm(a - b), np.linalg.norm(c - b); d = min(r[i], la * .499, lc * .499)
        s, e = b + (a - b) / la * d, b + (c - b) / lc * d; t = np.linspace(0, 1, k + 1)[:, None]; w = .586
        num = (1 - t) ** 2 * s + 2 * w * t * (1 - t) * b + t ** 2 * e; out.append(num / ((1 - t) ** 2 + 2 * w * t * (1 - t) + t ** 2))
    return np.vstack(out)
def rrect(w, h, r, cx=0, cy=0, k=8):
    """Прямокутник із заокругленням, проти годинникової, початок — низ посередині. r — число або [нл, нп, вп, вл]."""
    r = np.broadcast_to(r, 4); q = [(0, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, -h / 2)]
    return fil(q, [0, r[1], r[2], r[3], r[0]], True, k) + A([cx, cy])
def quad(n, m, flip=False):   # рядки вниз, стовпці вправо, якщо дивитися ззовні
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing='ij'); a = (i * m + j).ravel(); f = np.c_[a, a + m, a + 1, a + 1, a + m, a + m + 1].reshape(-1, 3); return f[:, ::-1] if flip else f
def arc(p): return np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
def spline(pts, n=60):
    from scipy.interpolate import CubicSpline
    p = A(pts, float); return CubicSpline(arc(p), p)(np.linspace(0, arc(p)[-1], n))
def offset(o, d):
    e = np.roll(o, -1, 0) - o; t = e + np.roll(e, 1, 0); t = t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9); return o + d * np.c_[t[:, 1], -t[:, 0]]
def rot(ax, deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a); return {'x': A([[1, 0, 0], [0, c, -s], [0, s, c]]), 'y': A([[c, 0, s], [0, 1, 0], [-s, 0, c]]), 'z': A([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[ax]
# ---------- картинки ----------
def load(path):
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if im.shape[2] == 4: a = im[..., 3:] / 255; im = (im[..., :3] * a + 255 * (1 - a)).astype('u1')
    return im
def rect(im, q, w, h):
    """Випрямити чотирикутник фото (лв, пв, пн, лн) у картинку w×h."""
    return cv2.warpPerspective(im, cv2.getPerspectiveTransform(A(q, 'f4'), A([[0, 0], [w, 0], [w, h], [0, h]], 'f4')), (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
def mono(k, c): k[..., :3] = c; return k   # однотонний напис: файл у рази легший
def unroll(im, cx, r, y0, y1, w, h, lim=62):
    """Розгорнути циліндр з фото: ±lim градусів — з фото, решта — колір рядка. r, cx — числа або пари (вгорі, внизу)."""
    v = (np.arange(h) + .5) / h; th = ((np.arange(w) + .5) / w - .5) * TAU; R = np.interp(v, [0, 1], np.broadcast_to(r, 2)); C = np.interp(v, [0, 1], np.broadcast_to(cx, 2)); L = np.radians(lim)
    X = C[:, None] + R[:, None] * np.sin(np.clip(th, -L, L))[None]; Y = np.repeat((y0 + (y1 - y0) * v)[:, None], w, 1); t = cv2.remap(im, X.astype('f4'), Y.astype('f4'), cv2.INTER_CUBIC).astype(float)
    base = cv2.GaussianBlur(np.median(t, axis=1, keepdims=True).astype('f4'), (1, 0) if h < 9 else (1, 9), 0); k = np.clip((np.abs(th) - L * .75) / (L * .25), 0, 1)[None, :, None]; return np.clip(t * (1 - k) + base * k, 0, 255).astype('u1')
def key(im, bg, lo=18, hi=60):
    """Напис окремо від тла: bg — колір тла (BGR) або картинка; повертає BGRA."""
    d = np.abs(im.astype(float) - bg).max(2); return np.dstack([im, (np.clip((d - lo) / (hi - lo), 0, 1) * 255).astype('u1')])
def nmap(h, k):
    gx, gy = cv2.Sobel(h.astype('f4'), cv2.CV_32F, 1, 0) * k, cv2.Sobel(h.astype('f4'), cv2.CV_32F, 0, 1) * k; n = np.dstack([-gx, gy, np.ones_like(gx)]); n /= np.linalg.norm(n, axis=2, keepdims=True); return ((n[..., ::-1] * .5 + .5) * 255).astype('u1')
class Kit:
    def __init__(s): s.g = Glb(); s.T = np.eye(3); s.o = np.zeros(3); s.parts = []
    def mat(s, c='#ffffff', tex=None, dim=1., q=86, normal=None, **k):
        return s.g.material(s.g.image(tex, q) if tex is not None else None, lin(c) * dim * (1 if k.get('metal') else GAIN), normal=s.g.image(normal, 80) if normal is not None else None, **k)
    def add(s, v, f, uv, mat):
        v = np.asarray(v, float) @ s.T.T + s.o; f = np.asarray(f); a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]; fn = np.cross(b - a, c - a); keep = np.linalg.norm(fn, axis=1) > 1e-10; f, fn = f[keep], fn[keep]
        ids = np.unique(np.round(v, 4), axis=0, return_inverse=True)[1].ravel(); n = np.zeros((ids.max() + 1, 3))
        for k in range(3): np.add.at(n, ids[f[:, k]], fn)
        n = n[ids]; n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); s.parts.append((v, f, uv, mat, n))
    def save(s, path, tilt=None):
        R = np.eye(3) if tilt is None else tilt
        for v, f, uv, m, n in s.parts: s.g.mesh(v @ R.T, f, uv, m, n @ R.T)
        s.g.save(path)
    def lathe(s, prof, mat, n=72, th=(-np.pi, np.pi), inside=False):
        """prof: [(радіус, y)] згори вниз."""
        p = A(prof, float); t = np.linspace(*th, n + 1); r, y = p[:, :1], p[:, 1:]; v = np.dstack([r * np.sin(t), np.repeat(y, n + 1, 1), r * np.cos(t)]).reshape(-1, 3)
        a = arc(p); u, w = np.meshgrid((t - t[0]) / (t[-1] - t[0]), a / max(a[-1], 1e-9)); s.add(v, quad(len(p), n + 1, inside), np.c_[u.ravel(), w.ravel()], mat)
    def prism(s, o, z0, z1, bevel, front, back, side, dome=0, zf=None, rings=8, hole=None):
        """Тіло з контуром o (проти годинникової) від z0 до z1; zf(x, y) — додатковий вигин."""
        o = A(o, float); lo, hi = o.min(0), o.max(0); w, h = hi - lo; c = (lo + hi) / 2; zf = zf or (lambda x, y: 0 * x); m = len(o); a = np.linspace(0, np.pi / 2, 5); b = bevel
        rows = [(-b * (1 - np.sin(t)), z1 - b * (1 - np.cos(t))) for t in a] + [(-b * (1 - np.sin(t)), z0 + b * (1 - np.cos(t))) for t in a[::-1]] if b else [(0, z1), (0, z0)]
        V, UV = [], []; al = arc(np.vstack([o, o[:1]])); 
        for d, z in rows: q = offset(o, d); q = np.vstack([q, q[:1]]); V.append(np.c_[q, z + zf(*q.T)]); UV.append(np.c_[al / al[-1], np.full(m + 1, (z1 - z) / (z1 - z0))])
        s.add(np.vstack(V), quad(len(rows), m + 1), np.vstack(UV), side)
        if hole is not None:                                          # плаский виріб зі справжнім отвором
            from scipy.spatial import Delaunay
            dense = lambda q: np.vstack([np.linspace(q[i], q[(i + 1) % len(q)], max(2, int(np.linalg.norm(q[(i + 1) % len(q)] - q[i]) / .12) + 1), endpoint=False) for i in range(len(q))]); e = dense(offset(o, -b) if b else o); h_ = dense(A(hole, float)); P = np.vstack([e, h_]); f = Delaunay(P).simplices; f = f[[cv2.pointPolygonTest(h_.astype('f4'), tuple(map(float, P[t].mean(0))), False) < 0 for t in f]]
            q1, q2 = P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]; neg = q1[:, 0] * q2[:, 1] - q1[:, 1] * q2[:, 0] < 0; f[neg] = f[neg][:, ::-1]; u, v = (P[:, 0] - lo[0]) / w, (hi[1] - P[:, 1]) / h; c0 = np.ones(len(P))
            s.add(np.c_[P, z1 * c0], f, np.c_[u, v], front); s.add(np.c_[P, z0 * c0], f[:, ::-1], np.c_[1 - u, v], back); q = np.vstack([h_, h_[:1]]); s.add(np.vstack([np.c_[q, z1 + 0 * q[:, 0]], np.c_[q, z0 + 0 * q[:, 0]]]), quad(2, len(q), True), None, side); return
        rings = rings if dome else 1
        e = offset(o, -b) if b else o; e = np.vstack([e, e[:1]]); rr = np.linspace(0, 1, rings + 1)
        P = np.vstack([c + (e - c) * r for r in rr]); lift = np.repeat(dome * np.sqrt(np.maximum(0, 1 - rr ** 3)), m + 1); u, v = (P[:, 0] - lo[0]) / w, (hi[1] - P[:, 1]) / h
        if front is not None: s.add(np.c_[P, z1 + lift + zf(*P.T)], quad(rings + 1, m + 1), np.c_[u, v], front)
        if back is not None: s.add(np.c_[P, z0 - lift + zf(*P.T)], quad(rings + 1, m + 1, True), np.c_[1 - u, v], back)
    def box(s, c, size, r, mat, bevel=None): c = A(c, float); w, h, d = size; s.prism(rrect(w, h, r, c[0], c[1]), c[2] - d / 2, c[2] + d / 2, min(r, d / 2) * .7 if bevel is None else bevel, mat, mat, mat, rings=3)
    def sweep(s, path, sec, mat, wdir=None, closed=False, caps=True):
        """Протягти переріз sec (ширина, товщина) уздовж шляху; wdir — куди дивиться ширина."""
        p = A(path, float); n = len(p); t = (np.roll(p, -1, 0) - np.roll(p, 1, 0)) if closed else np.gradient(p, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True)
        if wdir is None:
            b = np.cross(t[0], [0, 0, 1.]); b = np.cross(t[0], [1., 0, 0]) if np.linalg.norm(b) < .1 else b; B = []
            for k in t: b = b - k * (b @ k); b /= np.linalg.norm(b); B.append(b)
            B = A(B)
        else: B = np.broadcast_to(A(wdir, float), p.shape); B = B - t * (B * t).sum(1, keepdims=True); B = B / np.linalg.norm(B, axis=1, keepdims=True)
        N = np.cross(B, t); sec = A(sec, float); sec = np.vstack([sec, sec[:1]]); m = len(sec)
        if closed: p, B, N = [np.vstack([q, q[:1]]) for q in (p, B, N)]; n += 1
        V = (p[:, None] + sec[None, :, :1] * B[:, None] + sec[None, :, 1:] * N[:, None]).reshape(-1, 3); w = np.ptp(sec[:, 0]); al = arc(p)
        u = (sec[:, 0] - sec[:, 0].min()) / w; u = np.where(sec[:, 1] > 0, 1 - u, u); s.add(V, quad(n, m), np.c_[np.tile(u, n), np.repeat(al / al[-1], m)], mat)   # напис читається з обох боків
        if caps and not closed:
            for i, fl in ((0, False), (n - 1, True)):
                q = V.reshape(n, m, 3)[i]; k = np.arange(m - 1) + 1; f = np.c_[np.zeros(m - 1, int), k, k % (m - 1) + 1]; s.add(np.vstack([q.mean(0), q[:-1]]), f if not fl else f[:, ::-1], np.zeros((m, 2)) + .5, mat)
    def tube(s, path, r, mat, closed=False, n=12): a = np.arange(n) / n * TAU; s.sweep(path, np.c_[np.cos(a), np.sin(a)] * r, mat, closed=closed)
    def ribbon(s, path, w, th, mat, wdir, closed=False): s.sweep(path, rrect(w, th, th * .45, k=2), mat, wdir, closed)
    def ring(s, c, r, wire, mat, plane='xy', n=36):
        a = np.arange(n) / n * TAU; i, j = {'xy': (0, 1), 'xz': (0, 2), 'yz': (2, 1)}[plane]; p = np.tile(A(c, float), (n, 1)); rx, ry = np.broadcast_to(r, 2); p[:, i] += rx * np.cos(a); p[:, j] += ry * np.sin(a); s.tube(p, wire, mat, True)
    def pillow(s, o, H, mat, z=0, p=2.4, q=.6, rings=18, c=None, box=None, bump=None, shrink=1.):
        """Надута форма за контуром: товщина H посередині, край зведено до нуля."""
        o = A(o, float); lo, hi = (o.min(0), o.max(0)) if box is None else box; c = (o.min(0) + o.max(0)) / 2 if c is None else A(c, float); e = np.vstack([o, o[:1]]); m = len(e); rr = np.sin(np.linspace(0, np.pi / 2, rings + 1))
        P = np.vstack([c + (e - c) * r for r in rr]); up = np.repeat(H / 2 * np.maximum(0, 1 - rr ** p) ** q, m); up = up if bump is None else up * bump(*P.T); Q = c + (P - c) * shrink; u, v = (Q[:, 0] - lo[0]) / (hi[0] - lo[0]), (hi[1] - Q[:, 1]) / (hi[1] - lo[1]); f = quad(rings + 1, m)
        s.add(np.vstack([np.c_[P, z + up], np.c_[P, z - up]]), np.vstack([f, f[:, ::-1] + len(P)]), np.vstack([np.c_[u, v]] * 2), mat)
