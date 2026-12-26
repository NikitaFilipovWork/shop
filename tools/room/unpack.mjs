/** Меблі й матеріали Poly Haven з npm-пакета fitout-assets: node unpack.mjs ПАПКА_ПАКЕТА КУДИ
 *  Файли пакета не виконуємо — лише дістаємо з тексту моделі. КУДИ/ph — моделі, КУДИ/diff — картинки. */
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { NodeIO } from '@gltf-transform/core'
import { ALL_EXTENSIONS } from '@gltf-transform/extensions'
import { dequantize, textureCompress } from '@gltf-transform/functions'
import { MeshoptDecoder } from 'meshoptimizer'
import sharp from 'sharp'

const [from, out] = process.argv.slice(2)
await MeshoptDecoder.ready
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder })
for (const d of ['ph', 'diff']) mkdirSync(`${out}/${d}`, { recursive: true })
for (const f of readdirSync(`${from}/models`)) {
  if (f.includes('-lite')) continue
  const data = readFileSync(`${from}/models/${f}`, 'utf8').match(/[A-Za-z0-9+/=]{200,}/)[0]
  const d = await io.readBinary(new Uint8Array(Buffer.from(data, 'base64')))
  await d.transform(dequantize(), textureCompress({ encoder: sharp, targetFormat: 'png' }))
  for (const e of d.getRoot().listExtensionsUsed()) if (/meshopt|quantiz|webp/i.test(e.extensionName)) e.dispose()
  const name = f.replace(/\.js$/, '')
  await io.write(`${out}/ph/${name}.glb`, d)
  for (const t of d.getRoot().listTextures()) {
    const kind = t.getName().match(/(diff|nor_gl|arm)/)?.[1]
    if (kind) writeFileSync(`${out}/diff/${name}.${kind}.png`, t.getImage())
  }
}
