/** Стискає кімнату й складає полегшені товари в один файл.
 *  npm i @gltf-transform/core @gltf-transform/functions @gltf-transform/extensions meshoptimizer sharp
 *  node pack.mjs room_raw.glb ПАПКА_МОДЕЛЕЙ КУДИ */
import { readdirSync, statSync } from 'node:fs'
import { NodeIO } from '@gltf-transform/core'
import { ALL_EXTENSIONS } from '@gltf-transform/extensions'
import { dedup, mergeDocuments, prune, quantize, simplify, textureCompress, unpartition, weld } from '@gltf-transform/functions'
import { MeshoptSimplifier } from 'meshoptimizer'
import sharp from 'sharp'

const [raw, models, out] = process.argv.slice(2)
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS)
await MeshoptSimplifier.ready
const triangles = (doc) => doc.getRoot().listMeshes().flatMap((m) => m.listPrimitives()).reduce((n, p) => n + (p.getIndices()?.getCount() ?? 0) / 3, 0)

if (raw !== '-') {
  const room = await io.read(raw)
  for (const m of room.getRoot().listMaterials()) m.setMetallicRoughnessTexture(null)
  await room.transform(dedup(), weld(), prune({ keepAttributes: false }), quantize({ quantizeTexcoord: 14, quantizePosition: 16 }), textureCompress({ encoder: sharp, targetFormat: 'webp', quality: 84, effort: 6 }))
  await io.write(`${out}/room.glb`, room)
  console.log('room', triangles(room) | 0, 'трикутників', (statSync(`${out}/room.glb`).size / 1024) | 0, 'КБ')
}

const goods = await io.read(`${models}/${readdirSync(models)[0]}`)
goods.getRoot().listScenes().forEach((s) => s.dispose())
const scene = goods.createScene('goods')
for (const n of goods.getRoot().listNodes()) n.dispose()
for (const m of goods.getRoot().listMeshes()) m.dispose()
await goods.transform(prune())
for (const file of readdirSync(models)) {
  const one = await io.read(`${models}/${file}`)
  const before = triangles(one)
  const small = file.startsWith('ruchka') || file.startsWith('sterzhen')
  await one.transform(weld(), simplify({ simplifier: MeshoptSimplifier, ratio: Math.min(1, 5000 / before), error: 0.004 }), prune(), quantize({ quantizeNormal: 8 }), textureCompress({ encoder: sharp, targetFormat: 'webp', resize: small ? [512, 512] : [640, 640], quality: 78, effort: 6 }))
  const holder = goods.createNode(file.replace('.glb', ''))
  scene.addChild(holder)
  const map = mergeDocuments(goods, one)
  for (const s of one.getRoot().listScenes()) {
    const copy = map.get(s)
    for (const n of copy.listChildren()) holder.addChild(n)
    copy.dispose()
  }
  console.log(file.slice(0, 30), before | 0, '→', triangles(one) | 0)
}
goods.getRoot().setDefaultScene(scene)
await goods.transform(dedup(), prune(), unpartition())
await io.write(`${out}/goods.glb`, goods)
console.log('goods', (statSync(`${out}/goods.glb`).size / 1024) | 0, 'КБ')
