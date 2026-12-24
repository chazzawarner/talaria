import { useMemo } from 'react'
import { AdditiveBlending, Color, CustomBlending, LatheGeometry, OneFactor, OneMinusSrcAlphaFactor, ShaderMaterial, Vector2 } from 'three'
import type { P } from '../scene'

/** Exhaust in air: a narrow column that the air holds together, with bright knots where its shocks cross. In
 *  units of the nozzle's radius. All of it is drawn to look like the webcast; the run has no exhaust in it. */
const column = (wide: (f: number) => number, long: number) => {
  const n = 48
  return new LatheGeometry(Array.from({ length: n + 1 }, (_, i) => new Vector2(wide(i / n), -(i / n) * long)), 28).rotateX(Math.PI / 2)
}
const [CORE, GLOW] = [column((f) => 0.9 - 0.45 * f, 22), column((f) => 0.95 + 1.5 * f ** 0.6 - 0.9 * f ** 3, 62)]

/** Thin where it is seen edge on, so no outline shows. */
const gas = (long: number, near: Color, far: Color, strength: number, knots: number, glow: boolean) => new ShaderMaterial({
  transparent: true, depthWrite: false,
  ...(glow ? { blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor } : { blending: AdditiveBlending }),
  uniforms: { reach: { value: long }, near: { value: near }, far: { value: far }, strength: { value: strength }, knots: { value: knots }, jump: { value: 0 } },
  vertexShader: `#include <common>
    #include <logdepthbuf_pars_vertex>
    varying float vDown; varying float vFace; varying float vRound;
    void main() { vec4 mvPosition = modelViewMatrix * vec4(position, 1.0); vDown = -position.z; vRound = atan(position.y, position.x);
      vec3 across = normalize(vec3(position.xy, 0.0001)); vec3 n = normalize(normalMatrix * across), v = normalize(-mvPosition.xyz), a = normalize(normalMatrix * vec3(0.0, 0.0, 1.0));
      vec3 side = v - a * dot(v, a); vFace = abs(dot(n, normalize(side + 0.0001)));
      gl_Position = projectionMatrix * mvPosition;
    #include <logdepthbuf_vertex>
    }`,
  fragmentShader: `#include <common>
    #include <logdepthbuf_pars_fragment>
    uniform float reach, strength, knots, jump; uniform vec3 near, far; varying float vDown, vFace, vRound;
    void main() {
    #include <logdepthbuf_fragment>
      float f = vDown / reach;
      float lick = 0.75 + 0.25 * sin(vDown * 0.55 - jump * 2.1 + 1.3 * sin(vRound * 2.0 + jump)) * smoothstep(0.1, 0.6, f);
      float knot = mix(1.0, 0.45 + 0.9 * pow(abs(cos(vDown * 0.75)), 6.0), knots * (1.0 - f));
      float a = clamp(strength * pow(vFace, 1.8) * pow(1.0 - f, 1.3) * lick * knot, 0.0, 1.0);
      gl_FragColor = vec4(mix(near, far, sqrt(f)) * a, a * 0.5);
    #include <colorspace_fragment>
    }`,
})

/** One engine's exhaust along -z, as long as its throttle. It flickers by rows, not by the clock, so a paused run is still. */
export function Flame({ at, size, share, k }: { at: P; size: number; share: number; k: number }) {
  const { core, glow } = useMemo(() => ({
    core: gas(22, new Color(1, 0.8, 0.9), new Color(0.8, 0.35, 0.6), 0.5, 1, false),
    glow: gas(62, new Color(0.62, 0.3, 0.7), new Color(0.95, 0.3, 0.1), 0.42, 0, true),
  }), [])
  if (share <= 0) return null
  core.uniforms.jump!.value = glow.uniforms.jump!.value = k * 1.7
  return <group position={at} scale={[size, size, size * (0.45 + 0.55 * share)]} renderOrder={7}><mesh geometry={GLOW} material={glow} renderOrder={7} /><mesh geometry={CORE} material={core} renderOrder={8} /></group>
}
