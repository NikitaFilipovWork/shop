"""Маленький записувач GLB: деталі (вершини, грані, UV) + матеріали з картинками."""
import json, struct, numpy as np, cv2
def normals(v, f):
    n = np.zeros_like(v); a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    fn = np.cross(b - a, c - a)
    for k in range(3): np.add.at(n, f[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
class Glb:
    def __init__(s): s.bin = b''; s.views = []; s.acc = []; s.meshes = []; s.nodes = []; s.mats = []; s.tex = []; s.img = []
    def view(s, data, target=None):
        s.bin += b'\0' * (-len(s.bin) % 4); s.views.append({'buffer': 0, 'byteOffset': len(s.bin), 'byteLength': len(data), **({'target': target} if target else {})}); s.bin += data; return len(s.views) - 1
    def image(s, bgr, q=88):
        png = bgr.shape[2] == 4; ok, d = cv2.imencode('.png' if png else '.jpg', bgr, [] if png else [cv2.IMWRITE_JPEG_QUALITY, q])
        s.img.append({'bufferView': s.view(d.tobytes()), 'mimeType': 'image/png' if png else 'image/jpeg'}); s.tex.append({'source': len(s.img) - 1, 'sampler': 0}); return len(s.tex) - 1
    def material(s, tex=None, color=(1, 1, 1), rough=.85, metal=0, normal=None, nscale=1, mask=False, double=False):
        m = {'pbrMetallicRoughness': {'baseColorFactor': [*[float(c) for c in color], 1], 'roughnessFactor': rough, 'metallicFactor': metal}}
        if tex is not None: m['pbrMetallicRoughness']['baseColorTexture'] = {'index': tex}
        if normal is not None: m['normalTexture'] = {'index': normal, 'scale': nscale}
        if mask: m['alphaMode'] = 'MASK'; m['alphaCutoff'] = .5
        if double: m['doubleSided'] = True
        s.mats.append(m); return len(s.mats) - 1
    def mesh(s, v, f, uv, mat, n=None):
        v = np.asarray(v, 'f4'); f = np.asarray(f, 'u4').reshape(-1, 3); n = normals(v.astype(float), f) if n is None else n
        def acc(a, t, ct, tgt, **k): s.acc.append({'bufferView': s.view(a.tobytes(), tgt), 'componentType': ct, 'count': a.size if t == 'SCALAR' else len(a), 'type': t, **k}); return len(s.acc) - 1
        at = {'POSITION': acc(v, 'VEC3', 5126, 34962, min=v.min(0).tolist(), max=v.max(0).tolist()), 'NORMAL': acc(n.astype('f4'), 'VEC3', 5126, 34962)}
        if uv is not None: at['TEXCOORD_0'] = acc(np.asarray(uv, 'f4'), 'VEC2', 5126, 34962)
        i = f.astype('u2' if len(v) < 65535 else 'u4').ravel()
        s.meshes.append({'primitives': [{'attributes': at, 'indices': acc(i, 'SCALAR', 5123 if len(v) < 65535 else 5125, 34963), 'material': mat}]}); s.nodes.append({'mesh': len(s.meshes) - 1})
    def save(s, path):
        s.bin += b'\0' * (-len(s.bin) % 4); r = len(s.nodes)
        g = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [r]}], 'nodes': s.nodes + [{'children': list(range(r)), 'scale': [.1] * 3}], 'meshes': s.meshes, 'materials': s.mats, 'textures': s.tex, 'images': s.img, 'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 33071, 'wrapT': 33071}], 'accessors': s.acc, 'bufferViews': s.views, 'buffers': [{'byteLength': len(s.bin)}]}
        j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4)
        open(path, 'wb').write(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(s.bin)) + struct.pack('<II', len(j), 0x4E4F534A) + j + struct.pack('<II', len(s.bin), 0x004E4942) + s.bin)
