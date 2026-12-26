/** Полегшені товари для кімнати: node lite.mjs ПАПКА_МОДЕЛЕЙ КУДИ */
import { mkdirSync, readdirSync } from 'node:fs'
import { NodeIO } from '@gltf-transform/core'
import { ALL_EXTENSIONS } from '@gltf-transform/extensions'
import { dequantize, prune, simplify, weld } from '@gltf-transform/functions'
import { MeshoptSimplifier } from 'meshoptimizer'
const [models, out] = process.argv.slice(2)
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS)
await MeshoptSimplifier.ready
mkdirSync(out, { recursive: true })
const MAX = { riukzak: 18000, sumka: 6000, pliashechka: 6000, termokruzhka: 5000, taimer: 5000, portfel: 4000, penal: 4500, brelok: 4000, beidzh: 3500, ruchka: 1800, sterzhen: 900 }
const count = (d) => d.getRoot().listMeshes().flatMap((m) => m.listPrimitives()).reduce((n, p) => n + (p.getIndices()?.getCount() ?? 0) / 3, 0)
for (const f of readdirSync(models)) {
  const d = await io.read(`${models}/${f}`)
  const n = count(d)
  await d.transform(dequantize(), weld(), simplify({ simplifier: MeshoptSimplifier, ratio: Math.min(1, (MAX[f.split('-')[0]] ?? 4500) / n), error: 0.004 }), prune())
  await io.write(`${out}/${f}`, d)
  console.log(f.slice(0, 40), n | 0, '→', count(d) | 0)
}
