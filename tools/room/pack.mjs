/** Складає кімнату в один файл: node pack.mjs ПАПКА_ЗАПІКАННЯ КУДИ hi|lo
 *  Світло лежить у occlusionTexture (друга розгортка), сцена на сайті переставляє його в lightMap. */
import { readFileSync, statSync, writeFileSync } from 'node:fs'
import { NodeIO } from '@gltf-transform/core'
import { ALL_EXTENSIONS } from '@gltf-transform/extensions'
import { dedup, joinPrimitives, prune, quantize, simplifyPrimitive, unpartition, weldPrimitive } from '@gltf-transform/functions'
import { MeshoptSimplifier } from 'meshoptimizer'
import sharp from 'sharp'

const [dir, out, kind] = process.argv.slice(2)
const hi = kind === 'hi'
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS)
await MeshoptSimplifier.ready
const doc = await io.read(`${dir}/room_raw.glb`)
const root = doc.getRoot()
const LIGHT = hi ? 2048 : 1024
const HEAVY = { linb: 0.5, linen: 0.3, linp: 0.4, lint: 0.4, linr: 0.5, knit: 0.5, potted_plant_02_pot: 0.5, potted_plant_01_pot: 0.5, potted_plant_04: 0.5, potted_plant_01_leaves: 0.7, soon2: 0.6, soon3: 0.45, soon: 0.6, glow: 0.35 }
const FINE = { lantern: 0.0005, linb: 0.0008 }
const LESS = hi ? 1 : 0.5

/** Телефон малює стіни й меблі без рельєфу: тіні від волокон і швів одразу кладемо на сам малюнок. */
const painted = new Map()
async function relief(m) {
  const [map, bumps] = [m.getBaseColorTexture(), m.getNormalTexture()]
  if (!bumps) return
  m.setNormalTexture(null)
  if (!map) return
  // Не за іменами: Image_0 є і в рюкзака, і в термокружки.
  if (!painted.has(map)) painted.set(map, new Map())
  const done = painted.get(map)
  if (!done.has(bumps)) {
    const { data, info } = await sharp(map.getImage()).ensureAlpha().raw().toBuffer({ resolveWithObject: true })
    const n = await sharp(bumps.getImage()).resize(info.width, info.height, { fit: 'fill' }).removeAlpha().raw().toBuffer()
    const force = m.getNormalScale()
    for (let i = 0, j = 0; i < data.length; i += 4, j += 3) {
      const light = 1 + force * ((n[j] / 127.5 - 1) * -0.45 + (n[j + 1] / 127.5 - 1) * 0.6)
      const k = Math.min(1.6, Math.max(0.45, light)) ** 0.4545
      for (let c = 0; c < 3; c++) data[i + c] = Math.min(255, data[i + c] * k)
    }
    done.set(bumps, doc.createTexture(map.getName()).setImage(await sharp(data, { raw: info }).png().toBuffer()).setMimeType('image/png'))
  }
  m.setBaseColorTexture(done.get(bumps))
}
if (!hi) for (const m of root.listMaterials()) await relief(m)

const lights = {}
for (const name of ['floor', 'shell', 'desk', 'props', 'goods', 'soon']) {
  const size = name === 'soon' ? LIGHT / 2 : LIGHT
  const image = await sharp(`${dir}/light-${name}.png`).resize(size, size, { kernel: 'cubic' }).webp({ quality: hi ? 82 : 78, effort: 6, smartSubsample: true }).toBuffer()
  lights[name] = doc.createTexture(`light-${name}`).setImage(image).setMimeType('image/webp')
  console.log('light', name, (image.length / 1024) | 0, 'КБ')
}

const full = Object.keys(JSON.parse(readFileSync(`${dir}/scene.json`, 'utf8')).things) // Blender обрізає імена до 63 знаків
const made = new Map() // спільні матеріали: атлас + малюнок + блиск
const names = []
for (const node of root.listNodes()) {
  const mesh = node.getMesh()
  if (!mesh) continue
  const own = full.find((name) => name === node.getName() || (name.length > 63 && name.startsWith(node.getName()))) ?? node.getName()
  node.setName(own)
  if (own === 'sky') continue
  const atlas = own in lights ? own : mesh.listPrimitives().some((p) => p.getMaterial().getName().startsWith('soon')) ? 'soon' : 'goods'
  if (atlas === own) node.setName(`room-${own}`)
  else names.push(own)
  const groups = new Map()
  for (const p of mesh.listPrimitives()) {
    const m = p.getMaterial()
    const name = m.getName().replace(/\.\d+$/, '')
    const k = atlas === 'goods' ? (hi ? 1 : 0.55) : (HEAVY[name] ?? 1) * ((HEAVY[name] ?? 1) < 1 || !hi ? LESS : 1)
    weldPrimitive(p)
    if (k < 1) simplifyPrimitive(p, { simplifier: MeshoptSimplifier, ratio: k, error: (FINE[name] ?? (name.includes('_pot') || name === 'potted_plant_04' ? 0.006 : atlas === 'goods' ? 0.002 : 0.0015)) * (hi ? 1 : 3) })
    const map = m.getBaseColorTexture()
    const rough = m.getRoughnessFactor()
    const plain = m.getAlphaMode() === 'OPAQUE' && m.getMetallicFactor() < 0.5 && Math.max(...m.getEmissiveFactor()) === 0
    const step = rough < 0.32 ? 0.25 : rough < 0.5 ? 0.42 : rough < 0.72 ? 0.6 : 0.92
    const solid = !m.getDoubleSided() || atlas !== 'goods'
    const key = plain ? [atlas, map?.getName() ?? '', atlas === 'goods' ? (map ? own + name : '') : '', step, solid].join('|') : `${atlas}|${own}|${m.getName()}`
    let shared = made.get(key)
    if (!shared) {
      shared = m.clone().setName(plain ? `${atlas}-${(map?.getName() ?? 'plain').replace('_diff', '')}` : `${atlas}-${name}`).setOcclusionTexture(lights[atlas]).setMetallicRoughnessTexture(null)
      shared.getOcclusionTextureInfo().setTexCoord(1)
      if (atlas !== 'goods') shared.setDoubleSided(/leaves|lantern|soon/.test(name))
      if (plain) shared.setRoughnessFactor(step).setBaseColorFactor([1, 1, 1, 1])
      if (!plain && name.includes('leaves')) shared.setRoughnessFactor(0.55)
      made.set(key, shared)
    }
    if (!map && !shared.getNormalTexture()) p.setAttribute('TEXCOORD_0', null)
    for (const s of p.listSemantics()) if (!['POSITION', 'NORMAL', 'TEXCOORD_0', 'TEXCOORD_1'].includes(s)) p.setAttribute(s, null)
    if (plain) {
      const n = p.getAttribute('POSITION').getCount()
      const c = m.getBaseColorFactor().slice(0, 3).map((v) => Math.round(Math.min(1, v) * 65535))
      const a = new Uint16Array(n * 4)
      for (let i = 0; i < n; i++) a.set([...c, 65535], i * 4)
      p.setAttribute('COLOR_0', doc.createAccessor().setType('VEC4').setArray(a).setNormalized(true).setBuffer(root.listBuffers()[0]))
    }
    p.setMaterial(shared)
    groups.set(shared, [...(groups.get(shared) ?? []), p])
  }
  for (const list of groups.values()) {
    if (list.length < 2) continue
    const joined = joinPrimitives(list)
    for (const p of list) p.dispose()
    mesh.addPrimitive(joined)
  }
}
await doc.transform(dedup(), prune({ keepAttributes: true }), quantize({ quantizePosition: 14, quantizeNormal: 8, quantizeTexcoord: 14, quantizeColor: 16 }))

const BIG = { floor: 1024, oak: 1024, bead: 1024, board: 1024, plaster: 512, floor_n: 1024, oak_n: 512, bead_n: 512, board_n: 512, plaster_n: 512, linen: 512, linen_n: 512, wool: 512, wool_n: 512, knit: 512, knit_n: 512, wicker: 512, wicker_n: 512, velvet: 256, velvet_n: 256, potted_plant_04_diff: 512, potted_plant_04_nor_gl: 256, globe: 512, soon_kosa: 512, soon_klit: 512, soon_line: 1024 }
const CLEAR = new Set(['oak', 'floor', 'bead', 'knit', 'linen']) // найбільше на екрані: чіткі й на телефоні
for (const t of root.listTextures()) {
  const name = t.getName()
  if (name.startsWith('light-')) continue
  const [w, h] = t.getSize()
  const normal = /_n$|_nor_gl$/.test(name) || root.listMaterials().some((m) => m.getNormalTexture() === t)
  const max = (BIG[name] ?? (normal ? 512 : name.startsWith('potted') ? 1024 : 1024)) / (hi || CLEAR.has(name) ? 1 : 2)
  const k = Math.min(1, max / Math.max(w, h))
  const image = await sharp(t.getImage()).resize(Math.max(4, Math.round(w * k)), Math.max(4, Math.round(h * k)), { fit: 'fill' }).webp({ quality: normal ? 72 : hi ? 80 : 76, alphaQuality: 80, effort: 6 }).toBuffer()
  t.setImage(image).setMimeType('image/webp')
}
await doc.transform(prune({ keepAttributes: true }), unpartition())
const file = `${out}/room-${kind}.glb`
await io.write(file, doc)
const tris = (list) => list.reduce((n, p) => n + p.getIndices().getCount() / 3, 0) | 0
const prims = root.listMeshes().flatMap((m) => m.listPrimitives())
const tex = root.listTextures().map((t) => [t.getName(), (t.getImage().length / 1024) | 0]).sort((a, b) => b[1] - a[1])
console.log(kind, 'трикутників', tris(prims), 'викликів', prims.length, 'текстур', tex.length, tex.reduce((n, t) => n + t[1], 0), 'КБ, файл', (statSync(file).size / 1024) | 0, 'КБ')
console.log(tex.slice(0, 26).map((t) => t.join(' ')).join(', '))
for (const n of root.listNodes()) if (n.getName().startsWith('room-')) console.log(n.getName(), n.getMesh().listPrimitives().map((p) => `${p.getMaterial().getName()} ${(p.getIndices().getCount() / 3) | 0}`).join(', '))
writeFileSync(`${out}/things.json`, JSON.stringify(names.sort()))
