import { useEffect, useMemo, useRef, useState } from 'react'
import { useFrame } from '@react-three/fiber'
import { RoundedBox } from '@react-three/drei'
import * as THREE from 'three'
import { Capsule } from './Capsule'
import { CAPSULES } from '../lib/colors'

/**
 * A seven-day pill organizer, the plastic Sun–Sat box most people already keep by the kettle.
 * The parent drives it through `control.current`:
 *   lids:  number[7]  0 = closed, 1 = open
 *   lift:  0..1       today's pills rise out of their compartment and line up in the air
 *   taken: 0..1       today's pills are marked taken one after another (they pop and a green ring closes)
 * Values are damped here so any driver (time, scroll) looks smooth. `instant` skips damping.
 */

export const DAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S']
export const LID_COLORS = ['#c2410c', '#0f766e', '#2563eb', '#6d28d9', '#b45309', '#15803d', '#475569']
export const PITCH = 1.08
export const SIZE = { w: 1, d: 1.15, h: 0.5, t: 0.05 }
export const TRAY_WIDTH = DAYS.length * PITCH + 0.16

const PLASTIC = { color: '#f6f7f4', roughness: 0.42, metalness: 0 }
export const dayX = (i) => (i - (DAYS.length - 1) / 2) * PITCH

// Pill layout inside one compartment (resting) and above it (lifted, in a row).
const REST = [
  { p: [-0.2, 0.14, -0.22], r: 0.6 },
  { p: [0.18, 0.14, 0.05], r: -0.9 },
  { p: [-0.12, 0.14, 0.3], r: 2.1 },
]
const LIFT = [
  [-0.62, 1.25, 0.2],
  [0, 1.42, 0.25],
  [0.62, 1.25, 0.2],
]
const ease = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2)
const clamp01 = (x) => Math.min(1, Math.max(0, x))

/** Day letter printed on each lid, drawn once into a canvas texture. */
function useLetterTexture(letter) {
  const [version, setVersion] = useState(0)
  const texture = useMemo(() => {
    const c = document.createElement('canvas')
    c.width = c.height = 256
    const t = new THREE.CanvasTexture(c)
    t.colorSpace = THREE.SRGBColorSpace
    t.anisotropy = 4
    return t
  }, [])
  useEffect(() => {
    let alive = true
    const family = '"Bricolage Grotesque Variable", "Atkinson Hyperlegible Next Variable", sans-serif'
    document.fonts?.load(`700 160px ${family}`).finally(() => alive && setVersion((v) => v + 1))
    return () => { alive = false }
  }, [])
  useEffect(() => {
    const c = texture.image
    const g = c.getContext('2d')
    g.clearRect(0, 0, 256, 256)
    g.fillStyle = 'rgba(255,255,255,0.92)'
    g.font = '700 170px "Bricolage Grotesque Variable", "Atkinson Hyperlegible Next Variable", sans-serif'
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillText(letter, 128, 140)
    texture.needsUpdate = true
  }, [letter, texture, version])
  useEffect(() => () => texture.dispose(), [texture])
  return texture
}

function Walls() {
  const { w, d, h, t } = SIZE
  return (
    <group>
      <mesh position={[0, t / 2, 0]} receiveShadow>
        <boxGeometry args={[w, t, d]} />
        <meshStandardMaterial {...PLASTIC} />
      </mesh>
      {[-1, 1].map((s) => (
        <mesh key={`fb${s}`} position={[0, h / 2, (s * (d - t)) / 2]} castShadow receiveShadow>
          <boxGeometry args={[w, h, t]} />
          <meshStandardMaterial {...PLASTIC} />
        </mesh>
      ))}
      {[-1, 1].map((s) => (
        <mesh key={`lr${s}`} position={[(s * (w - t)) / 2, h / 2, 0]} castShadow receiveShadow>
          <boxGeometry args={[t, h, d]} />
          <meshStandardMaterial {...PLASTIC} />
        </mesh>
      ))}
    </group>
  )
}

function Lid({ color, letter, lidRef }) {
  const { w, d, h } = SIZE
  const tex = useLetterTexture(letter)
  return (
    // hinge on the back top edge
    <group ref={lidRef} position={[0, h, -d / 2]}>
      <group position={[0, 0.035, d / 2 + 0.02]}>
        <RoundedBox args={[w + 0.02, 0.07, d + 0.06]} radius={0.03} smoothness={3} castShadow>
          <meshPhysicalMaterial color={color} transparent opacity={0.78} roughness={0.28} clearcoat={0.8} clearcoatRoughness={0.2} />
        </RoundedBox>
        {/* front tab you lift with a thumbnail */}
        <mesh position={[0, -0.02, d / 2 + 0.07]}>
          <boxGeometry args={[0.32, 0.03, 0.12]} />
          <meshPhysicalMaterial color={color} roughness={0.3} />
        </mesh>
        <mesh position={[0, 0.037, 0.05]} rotation-x={-Math.PI / 2}>
          <planeGeometry args={[0.62, 0.62]} />
          <meshBasicMaterial map={tex} transparent depthWrite={false} />
        </mesh>
      </group>
    </group>
  )
}

function Compartment({ index, isToday, control, instant, live }) {
  const lid = useRef()
  const pills = useRef([])
  const ring = useRef()
  const v = useRef({ lid: 0, lift: 0, taken: 0 })

  useFrame((state, delta) => {
    const c = control.current
    const a = v.current
    const k = instant ? 1 : null
    const damp = (cur, target, rate) => (k ? target : THREE.MathUtils.damp(cur, target, rate, delta))
    a.lid = damp(a.lid, c.lids[index] ?? 0, 5)
    a.lift = damp(a.lift, isToday ? c.lift : 0, 4)
    a.taken = damp(a.taken, isToday ? c.taken : 0, 4)

    if (lid.current) lid.current.rotation.x = -ease(clamp01(a.lid)) * 1.95

    const t = state.clock.elapsedTime
    const lift = ease(clamp01(a.lift))
    pills.current.forEach((g, i) => {
      if (!g) return
      const r = REST[i]
      const l = LIFT[i]
      const bob = live && lift > 0.6 ? Math.sin(t * 1.8 + i * 1.3) * 0.05 : 0
      g.position.set(
        THREE.MathUtils.lerp(r.p[0], l[0], lift),
        THREE.MathUtils.lerp(r.p[1], l[1], lift) + bob,
        THREE.MathUtils.lerp(r.p[2], l[2], lift),
      )
      g.rotation.set(0, THREE.MathUtils.lerp(r.r, 0, lift) + (live ? lift * Math.sin(t * 0.7 + i) * 0.4 : 0), lift * 0.35)
      // taken: each pill pops in turn
      const tk = clamp01(a.taken * 3.2 - i * 0.95)
      const pop = tk < 0.35 ? 1 + tk * 0.6 : Math.max(0, 1.21 - (tk - 0.35) * 1.9)
      const s = Math.max(pop, 0.0001)
      g.scale.setScalar(s)
      g.visible = s > 0.02
    })
    if (ring.current) {
      const done = ease(clamp01(a.taken * 1.15 - 0.15))
      ring.current.scale.setScalar(Math.max(done, 0.0001))
      ring.current.visible = done > 0.01
      ring.current.rotation.z = done * Math.PI
    }
  })

  return (
    <group position-x={dayX(index)}>
      <Walls />
      {REST.map((_, i) => (
        <group key={i} ref={(el) => (pills.current[i] = el)}>
          <Capsule colorA={CAPSULES[(index + i * 2) % CAPSULES.length].a} colorB="#f4f4f2" radius={0.1} length={0.2} rotation-z={Math.PI / 2} />
        </group>
      ))}
      <Lid color={LID_COLORS[index]} letter={DAYS[index]} lidRef={lid} />
      {/* "done": a green ring settles flat around today's rim once every pill is taken */}
      {isToday && (
        <mesh ref={ring} position={[0, SIZE.h + 0.12, 0]} rotation-x={-Math.PI / 2} visible={false}>
          <torusGeometry args={[0.74, 0.045, 16, 96]} />
          <meshStandardMaterial color="#16a34a" emissive="#16a34a" emissiveIntensity={0.35} roughness={0.3} />
        </mesh>
      )}
    </group>
  )
}

export function Organizer({ control, today, instant = false, live = true }) {
  return (
    <group>
      {/* the shared base plate the seven compartments sit on */}
      <RoundedBox args={[TRAY_WIDTH, 0.09, SIZE.d + 0.16]} radius={0.04} smoothness={3} position-y={-0.045} receiveShadow castShadow>
        <meshStandardMaterial {...PLASTIC} color="#eceee9" />
      </RoundedBox>
      {DAYS.map((_, i) => (
        <Compartment key={i} index={i} isToday={i === today} control={control} instant={instant} live={live} />
      ))}
      {/* a small hairline under today, so the eye finds it even with lids closed */}
      <mesh position={[dayX(today), 0.002, SIZE.d / 2 + 0.11]} rotation-x={-Math.PI / 2}>
        <planeGeometry args={[0.7, 0.035]} />
        <meshBasicMaterial color="#0d1b1a" />
      </mesh>
    </group>
  )
}

export const smoothstep = (a, b, x) => {
  const t = clamp01((x - a) / (b - a))
  return t * t * (3 - 2 * t)
}
