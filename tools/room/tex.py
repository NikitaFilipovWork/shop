"""Матеріали кімнати: скани Poly Haven (CC0) + власні малюнки → плитки, що повторюються без шва."""
import cv2, numpy as np, os, sys
SRC, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True); R = np.random.default_rng(3)
lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
srgb = lambda a: np.where(a <= .0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - .055)
rd = lambda n: cv2.imread(f'{SRC}/{n}.png')[..., ::-1].astype('f4') / 255
hexa = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], 'f4') / 255
def save(n, a, q=95): cv2.imwrite(f'{OUT}/{n}.png', (np.clip(a, 0, 1) * 255 + .5).astype('u1')[..., ::-1] if a.ndim == 3 else (np.clip(a, 0, 1) * 255 + .5).astype('u1'))
def up(a, s): h, w = a.shape[:2]; p = np.tile(a, (3, 3, 1) if a.ndim == 3 else (3, 3)); p = cv2.resize(p, (3 * s, 3 * s), interpolation=cv2.INTER_CUBIC); return p[s:2 * s, s:2 * s]
def fft_noise(s, bx, by, seed):                                        # шум без шва, розмитий по осях по-різному
    n = np.random.default_rng(seed).normal(size=(s, s)); fx = np.fft.fftfreq(s)[None]; fy = np.fft.fftfreq(s)[:, None]; k = np.exp(-((fx * bx) ** 2 + (fy * by) ** 2) * 2 * np.pi ** 2); a = np.real(np.fft.ifft2(np.fft.fft2(n) * k)); return (a / a.std()).astype('f4')
def blur(a, s): return np.dstack([np.real(np.fft.ifft2(np.fft.fft2(c) * np.exp(-((np.fft.fftfreq(a.shape[1])[None] * s) ** 2 + (np.fft.fftfreq(a.shape[0])[:, None] * s) ** 2) * 2 * np.pi ** 2))) for c in np.atleast_3d(a).transpose(2, 0, 1)]).astype('f4').reshape(a.shape)
def tone(a, target, contrast=1., flat=0.):                             # перефарбувати скан: середній колір — заданий, малюнок — зі скана
    a = lin(a); 
    if flat: a = a / np.maximum(blur(a, flat), 1e-3) * a.mean((0, 1))
    r = a / a.mean((0, 1)); return srgb(np.clip(lin(hexa(target)) * r ** contrast, 0, 1))
def normal(h, k):                                                      # висота -> нормалі (gl)
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k; dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k; n = np.dstack([-dx, dy, np.ones_like(h)]); return n / np.linalg.norm(n, axis=2, keepdims=True) * .5 + .5
# дуб: волокна вздовж x
g = up(rd('timber.grey-oak.diff'), 1024); f = up(rd('floor.oak.diff'), 1024); fib = fft_noise(1024, 60, .55, 1) * .5 + fft_noise(1024, 26, .8, 2) * .35
lum = lambda a: lin(a).mean(2)
rings = fft_noise(1024, 160, 7, 5); warp = fft_noise(1024, 200, 60, 6); wave = np.sin((np.arange(1024)[:, None] / 1024 * 2 * np.pi * 9) + warp * 2.2 + rings * .5)
v = (lum(g) / lum(g).mean()) ** 1.5 * (1 + .035 * fib) * (1 + .05 * wave) * (1 + .03 * rings); pores = np.clip(fft_noise(1024, 9, .5, 8) - 1.7, 0, 1); v *= 1 - .3 * pores
col = lin(hexa('#cfa97d'))[None, None] * np.dstack([v ** .8, v, v ** 1.25]); save('oak', srgb(np.clip(col, 0, 1))); save('oak_n', normal(cv2.GaussianBlur(v.astype('f4'), (0, 0), .7), 2.2)); save('oak_r', np.clip(.52 + .25 * pores - .1 * (v - 1), 0, 1))
# паркет «ялинкою»: теплий мед
h = up(rd('floor.oak-herringbone.diff'), 1024); hf = tone(h, '#c08d58', .78, 90); hf *= (1 + .02 * fft_noise(1024, 1, 1, 11))[..., None]; save('floor', hf); save('floor_n', up(rd('floor.oak-herringbone.nor_gl'), 1024)); save('floor_r', np.clip(up(rd('floor.oak-herringbone.arm'), 1024)[..., 1] * .75, 0, 1))
# фарбовані дошки: вертикальні, 4 на плитку
def boards(n, k, w=1024, groove=9):
    x = np.arange(w)[None]; p = w // k; d = np.minimum(x % p, p - x % p).astype('f4'); prof = np.clip(d / groove, 0, 1); prof = prof * prof * (3 - 2 * prof); grain = fft_noise(w, .9, 50, 21) * .5 + fft_noise(w, 3, 120, 22) * .5; shade = np.repeat(R.normal(size=(1, k)), p, 1)[:, :w] * .012
    h = prof * 1. + grain * .012; a = (1 + shade + .010 * grain) * (.62 + .38 * prof ** .6); save(n, srgb(np.clip(np.dstack([a * .84] * 3), 0, 1))); save(n + '_n', normal((np.tile(h, (1, 1)) if h.shape[0] == w else np.repeat(h, w, 0)).astype('f4'), 3.2)); save(n + '_r', np.clip(.5 + .03 * grain, 0, 1))
boards('board', 4); boards('bead', 8, groove=8)
# штукатурка
p = up(rd('wall.plaster-clay.diff'), 1024); a = tone(p, '#d9d9d9', .35, 30); a = np.dstack([a.mean(2) * (1 + .006 * fft_noise(1024, 1.2, 1.2, 31))] * 3); save('plaster', a); pn = up(rd('wall.plaster-clay.nor_gl'), 1024); save('plaster_n', pn)
# тканини: сірі, колір дає матеріал
for n, src, k, c in (('linen', 'fabric.linen', 1, 1.6), ('velvet', 'fabric.velvet', 1, 1.2), ('wool', 'floor.carpet-wool', 1, .9)):
    a = up(rd(src + '.diff'), 1024 if n != 'velvet' else 512); l = lum(a); l = l / l.mean(); save(n, srgb(np.clip(np.dstack([.62 * l ** c] * 3), 0, 1))); save(n + '_n', up(rd(src + '.nor_gl'), l.shape[0]))
# плетіння кошика й в'язаний плед
s = 512; y, x = np.mgrid[0:s, 0:s] / s; k = 12; u, w = x * k, y * k * 1.5; c = (np.floor(u) + np.floor(w)) % 2; fu, fw = u % 1 - .5, w % 1 - .5
hh = np.where(c > 0, np.sqrt(np.clip(1 - (2 * fw) ** 2, 0, 1)) * (.62 + .38 * np.cos(fu * np.pi)), np.sqrt(np.clip(1 - (2 * fu) ** 2, 0, 1)) * (.62 + .38 * np.cos(fw * np.pi))).astype('f4'); st = fft_noise(s, 2, 2, 41)
a = (.25 + .75 * hh ** .7) * (1 + .06 * st); save('wicker', srgb(np.clip(np.dstack([a * .56, a * .38, a * .21]), 0, 1))); save('wicker_n', normal(cv2.GaussianBlur(hh, (0, 0), 1.2), 7))
k = 16; u = x * k; col_ = u % 1; row = (y * 22) % 1; side = np.where(col_ < .5, col_ * 2, 2 - col_ * 2); v_ = (y * 22 - side * .9) % 1; loop = np.sqrt(np.clip(1 - (2 * v_ - 1) ** 2, 0, 1)) * np.sqrt(np.clip(1 - (2 * np.abs((col_ * 2) % 1 - .5)) ** 2 * .85, 0, 1)); loop = cv2.GaussianBlur(loop.astype('f4'), (0, 0), 1.4); loop *= 1 + .05 * fft_noise(s, 1.5, 1.5, 43)
a = .22 + .5 * loop; save('knit', srgb(np.clip(np.dstack([a] * 3), 0, 1))); save('knit_n', normal(loop, 6))
# силуети: тон у тон — розліновка, клітинка, поділки
def ink(n, w, h, f): a = np.ones((h, w), 'f4'); f(a); save(n, srgb(np.dstack([a * .9] * 3)))
def kosa(a):
    y, x = np.mgrid[0:a.shape[0], 0:a.shape[1]]; p = 1024 / 16.5
    for o in (.35, .75): a[np.abs((y / p) % 1.6 - o * 1.2) < .03] = .4
    a[np.abs(((x + y * .47) / p) % 2.5 - 1) < .022] = .6
def klit(a): p = 1024 / 16.5; y, x = np.mgrid[0:a.shape[0], 0:a.shape[1]]; a[(np.abs((x / p * 1.33) % 1 - .5) < .03) | (np.abs((y / p * 1.33) % 1 - .5) < .03)] = .55
def line(a):
    w = a.shape[1]; mm = w / 212
    for k in range(201): L = .5 if k % 10 == 0 else .36 if k % 5 == 0 else .24; x = int((6 + k) * mm); a[:int(a.shape[0] * L), x:x + 2] = .45
ink('soon_kosa', 1024, 1024, kosa); ink('soon_klit', 1024, 1024, klit); ink('soon_line', 2048, 256, line)
# картини й глобус
def art(n, w, h, f): k = 2; a = np.full((h * k, w * k, 3), hexa('#f6efe2'), 'f4'); f(a, w * k, h * k); a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA); a *= (1 + .018 * cv2.resize(fft_noise(512, 1.5, 1.5, 51), (w, h)))[..., None]; save(n, a)
c_ = lambda h: tuple(float(v) for v in hexa(h))
def hills(a, w, h):
    cv2.circle(a, (int(w * .66), int(h * .3)), int(w * .13), c_('#e3a94c'), -1, cv2.LINE_AA)
    for y0, amp, ph, c in ((.55, .07, .4, '#a9bdd3'), (.66, .08, 2.2, '#8ea58a'), (.8, .06, 4., '#c97f5f')): x = np.arange(w); y = h * (y0 + amp * np.sin(x / w * 5 + ph)); cv2.fillPoly(a, [np.stack([np.r_[x, w, 0], np.r_[y, h, h]], 1).astype('i4')], c_(c), cv2.LINE_AA)
    cv2.rectangle(a, (0, 0), (w - 1, h - 1), c_('#f6efe2'), int(w * .16))
def rainbow(a, w, h):
    for i, c in enumerate(('#c97f5f', '#e0b05a', '#eadcc0', '#9fb596', '#8fa9cc')): cv2.ellipse(a, (w // 2, int(h * .62)), (int(w * (.36 - .06 * i)),) * 2, 0, 180, 360, c_(c), int(w * .052), cv2.LINE_AA)
def whale(a, w, h):
    q = lambda *p: np.array([(int(x * w), int(y * h)) for x, y in p], 'i4'); cv2.ellipse(a, (int(w * .47), int(h * .55)), (int(w * .28), int(h * .15)), 0, 0, 360, c_('#6f84b4'), -1, cv2.LINE_AA); cv2.fillPoly(a, [q((.68, .56), (.84, .42), (.9, .45), (.82, .52), (.88, .58), (.74, .6))], c_('#6f84b4'), cv2.LINE_AA); cv2.ellipse(a, (int(w * .43), int(h * .61)), (int(w * .22), int(h * .08)), 0, 0, 180, c_('#dfe5f0'), -1, cv2.LINE_AA); cv2.circle(a, (int(w * .3), int(h * .54)), int(w * .014), c_('#2b2f45'), -1, cv2.LINE_AA)
    for s in (-1, 1): cv2.ellipse(a, (int(w * (.42 + s * .05)), int(h * .37)), (int(w * .05), int(h * .06)), 0, 180 if s < 0 else 180, 360, c_('#8fb0d6'), int(w * .014), cv2.LINE_AA)
    for i in range(3): x = np.linspace(.18, .82, 200); cv2.polylines(a, [np.stack([x * w, h * (.78 + .035 * i + .008 * np.sin(x * 40 + i))], 1).astype('i4')], False, c_('#a9bdd3'), int(w * .01), cv2.LINE_AA)
art('art_hills', 512, 640, hills); art('art_rainbow', 512, 640, rainbow); art('art_whale', 512, 640, whale)
n = fft_noise(1024, 60, 60, 71)[:512] + .5 * fft_noise(1024, 18, 18, 72)[:512]; land = np.clip((n - .35) * 9, 0, 1)[..., None]; save('globe', hexa('#7f9cc4') * (1 - land) + land * (hexa('#d9c08a') * .6 + hexa('#9db08a') * .4))
# небо за вікном
yy = np.linspace(0, 1, 256)[:, None, None]; n = fft_noise(512, 60, 24, 84)[:256, :384] + .5 * fft_noise(512, 22, 12, 82)[:256, :384] + .25 * fft_noise(512, 9, 6, 83)[:256, :384]; cl = np.clip((n - .45) * .7, 0, 1)[..., None] ** .8; save('sky', (hexa('#8fbdf0') * (1 - yy) + hexa('#dcebff') * yy) * (1 - cl) + 1.0 * cl)
