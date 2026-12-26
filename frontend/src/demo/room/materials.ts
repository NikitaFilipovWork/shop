/** Матеріали кімнати: світло й тіні пораховані наперед (tools/room), а відблиски й рельєф — наживо. */
import { Color, CustomToneMapping, Mesh, MeshBasicMaterial, ShaderChunk, SRGBColorSpace, type IUniform, type MeshStandardMaterial, type Object3D, type WebGLRenderer } from 'three'

const RANGE = 6 // найяскравіше світло на картинці; те саме число в tools/room/bake.py

/** Та сама тоналізація, що й у tools/room/look.py: м'які світлі місця, тепла плівка. */
export function toneMap(renderer: WebGLRenderer) {
  ShaderChunk.tonemapping_pars_fragment = ShaderChunk.tonemapping_pars_fragment.replace(
    'vec3 CustomToneMapping( vec3 color ) { return color; }',
    `vec3 CustomToneMapping( vec3 color ) {
      vec3 x = max( color, 0. ) * toneMappingExposure;
      x = saturate( x * ( 2.51 * x + .03 ) / ( x * ( 2.43 * x + .59 ) + .14 ) );
      return saturate( mix( vec3( dot( x, vec3( .2126, .7152, .0722 ) ) ), x, 1.04 ) );
    }`,
  )
  renderer.toneMapping = CustomToneMapping
  renderer.toneMappingExposure = 0.72 * 0.62
}

const LIGHT = /* glsl */ `
#if defined( RE_IndirectDiffuse )
  vec3 baked = texture2D( lightMap, vLightMapUv ).rgb * lightMapIntensity;
  float lit = dot( baked, vec3( .2126, .7152, .0722 ) ) * RECIPROCAL_PI;
  #ifdef USE_NORMALMAP_TANGENTSPACE
    vec3 toLight = normalize( ( viewMatrix * vec4( -.5, .75, .5, 0. ) ).xyz );
    baked *= clamp( 1. + dot( normal - nonPerturbedNormal, toLight ), .45, 1.6 );
  #endif
  #if defined( USE_ENVMAP ) && defined( ENVMAP_TYPE_PMREM )
    irradiance += mix( baked, getIBLIrradiance( geometryNormal ), uHeld );
  #else
    irradiance += baked;
  #endif
#endif
#if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
  radiance += getIBLRadiance( geometryViewDir, geometryNormal, material.roughness ) * mix( .12 + .88 * smoothstep( 0., 1.1, lit ), 1., uHeld );
#endif
`

/** Світло з'їхало сюди в occlusionTexture: стандартне місце для картинки з другою розгорткою. held: 0 — на місці, 1 — у руках. */
export function bake(root: Object3D, held: IUniform<number>, anisotropy: number) {
  const done = new Map<MeshStandardMaterial, MeshStandardMaterial>()
  root.traverse((o) => {
    if (!(o instanceof Mesh)) return
    const source = o.material as MeshStandardMaterial
    let m = done.get(source)
    if (!m) {
      m = source.clone()
      done.set(source, m)
      if (m.aoMap) {
        m.lightMap = m.aoMap
        m.aoMap = null
        m.lightMap.colorSpace = SRGBColorSpace
        m.lightMapIntensity = RANGE * Math.PI
        m.onBeforeCompile = (shader) => {
          shader.uniforms.uHeld = held
          shader.fragmentShader = shader.fragmentShader.replace('void main() {', 'uniform float uHeld;\nvoid main() {').replace('#include <lights_fragment_maps>', LIGHT)
        }
        m.customProgramCacheKey = () => 'room'
      }
      for (const t of [m.map, m.normalMap]) if (t) t.anisotropy = anisotropy
      m.dithering = true
    }
    o.material = m
  })
}

/** Небо за вікнами: яскравіше за кімнату. */
export function paintSky(root: Object3D) {
  const sky = root.getObjectByName('sky')
  if (!(sky instanceof Mesh)) return
  const { map } = sky.material as MeshStandardMaterial
  sky.material = new MeshBasicMaterial({ map, color: new Color(3.2, 3.2, 3.2) })
}
