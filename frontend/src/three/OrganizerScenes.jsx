import { useEffect, useMemo, useRef } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { ContactShadows } from '@react-three/drei'
import * as THREE from 'three'
import { Organizer, TRAY_WIDTH, dayX, smoothstep } from './Organizer'
import { Studio } from './Studio'
import { useReducedMotion } from '../lib/useReducedMotion'

const TODAY = new Date().getDay() // 0 = Sunday, matching the organizer's S M T W T F S

/** Pointer position in -1..1, read from the window so the canvas can sit under page text. */
function useWindowPointer() {
  const p = useRef({ x: 0, y: 0 })
  useEffect(() => {
    const onMove = (e) => {
      p.current.x = (e.clientX / window.innerWidth) * 2 - 1
      p.current.y = -((e.clientY / window.innerHeight) * 2 - 1)
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    return () => window.removeEventListener('pointermove', onMove)
  }, [])
  return p
}

/** Scale the organizer so it always fits the stage width. */
function Fit({ fill = 0.8, children }) {
  const viewport = useThree((s) => s.viewport)
  const scale = Math.min((viewport.width * fill) / TRAY_WIDTH, (viewport.height * 0.95) / 2.4, 1.25)
  return <group scale={scale}>{children}</group>
}

/* ---------------------------------------------------------------- hero */

function HeroRig({ reduced }) {
  const control = useRef({ lids: Array(7).fill(0), lift: 0, taken: 0 })
  const group = useRef()
  const pointer = useWindowPointer()
  const start = useRef(null)

  if (reduced) {
    control.current.lids = control.current.lids.map((_, i) => (i === TODAY ? 1 : 0))
    control.current.lift = 1
  }

  useFrame((state, delta) => {
    if (reduced) return
    if (start.current === null) start.current = state.clock.elapsedTime
    const t = state.clock.elapsedTime - start.current
    const c = control.current
    // One orchestrated moment: the lids open in a wave, the week closes again, today stays open
    // and its pills rise out to say "these are yours now".
    for (let i = 0; i < 7; i++) {
      const open = t > 0.35 + i * 0.1
      const shut = t > 1.9 + i * 0.07
      c.lids[i] = i === TODAY ? (open ? 1 : 0) : open && !shut ? 1 : 0
    }
    c.lift = t > 2.3 ? 1 : 0

    const g = group.current
    if (g) {
      g.rotation.y = THREE.MathUtils.damp(g.rotation.y, -0.08 + pointer.current.x * 0.14, 2.5, delta)
      g.rotation.x = THREE.MathUtils.damp(g.rotation.x, -pointer.current.y * 0.06, 2.5, delta)
    }
  })

  return (
    <group ref={group} rotation-y={-0.08}>
      <Fit>
        <group position-y={-0.55}>
          <Organizer control={control} today={TODAY} instant={reduced} live={!reduced} />
        </group>
      </Fit>
    </group>
  )
}

export function HeroScene() {
  const reduced = useReducedMotion()
  return (
    <Canvas
      shadows="percentage"
      dpr={[1, 2]}
      frameloop={reduced ? 'demand' : 'always'}
      camera={{ position: [0, 3.3, 7.4], fov: 28 }}
      onCreated={({ camera }) => camera.lookAt(0, 0.25, 0)}
      gl={{ antialias: true, alpha: true }}
      style={{ pointerEvents: 'none' }}
    >
      <Studio />
      <HeroRig reduced={reduced} />
      <ContactShadows position={[0, -0.62, 0]} color="#0d1b1a" opacity={0.28} blur={2.6} scale={16} far={3} />
    </Canvas>
  )
}

/* ---------------------------------------------------------------- scroll story */

// Camera keyframes along the story, as [progress, position, lookAt]. Today's compartment is the subject.
const tx = dayX(TODAY)
const KEYS = [
  [0.0, [-2.2, 5.6, 8.6], [0, 0.1, 0]],
  [0.3, [tx + 2.3, 4.1, 6.4], [tx, 0.7, 0]],
  [0.62, [tx - 1.6, 3.0, 5.0], [tx, 1.15, 0.2]],
  [1.0, [2.6, 6.4, 9.6], [0, 0.2, 0]],
]

function sampleKeys(p, outPos, outLook) {
  let i = 0
  while (i < KEYS.length - 2 && p > KEYS[i + 1][0]) i++
  const [p0, a0, l0] = KEYS[i]
  const [p1, a1, l1] = KEYS[i + 1]
  const k = smoothstep(p0, p1, p)
  outPos.set(...a0).lerp(new THREE.Vector3(...a1), k)
  outLook.set(...l0).lerp(new THREE.Vector3(...l1), k)
}

function StoryRig({ progress, reduced }) {
  const control = useRef({ lids: Array(7).fill(0), lift: 0, taken: 0 })
  const { camera, size } = useThree()
  const pos = useMemo(() => new THREE.Vector3(), [])
  const look = useMemo(() => new THREE.Vector3(), [])
  const curLook = useRef(new THREE.Vector3(0, 0.1, 0))

  useFrame((_, delta) => {
    const p = progress.get()
    const c = control.current
    c.lids = c.lids.map((_, i) => (i === TODAY ? smoothstep(0.2, 0.34, p) * (1 - smoothstep(0.84, 0.94, p)) : 0))
    c.lift = smoothstep(0.3, 0.46, p) * (1 - smoothstep(0.8, 0.9, p))
    c.taken = smoothstep(0.5, 0.7, p)

    sampleKeys(p, pos, look)
    // Narrow screens: back the camera off so the whole box stays in frame.
    const aspect = size.width / size.height
    const back = aspect < 1.1 ? 1.1 / aspect : 1
    pos.sub(look).multiplyScalar(back).add(look)
    if (reduced) {
      camera.position.copy(pos)
      curLook.current.copy(look)
    } else {
      camera.position.x = THREE.MathUtils.damp(camera.position.x, pos.x, 4, delta)
      camera.position.y = THREE.MathUtils.damp(camera.position.y, pos.y, 4, delta)
      camera.position.z = THREE.MathUtils.damp(camera.position.z, pos.z, 4, delta)
      curLook.current.x = THREE.MathUtils.damp(curLook.current.x, look.x, 4, delta)
      curLook.current.y = THREE.MathUtils.damp(curLook.current.y, look.y, 4, delta)
      curLook.current.z = THREE.MathUtils.damp(curLook.current.z, look.z, 4, delta)
    }
    camera.lookAt(curLook.current)
  })

  return <Organizer control={control} today={TODAY} instant={reduced} live={!reduced} />
}

export function StoryScene({ progress }) {
  const reduced = useReducedMotion()
  return (
    <Canvas
      shadows="percentage"
      dpr={[1, 2]}
      camera={{ position: KEYS[0][1], fov: 30 }}
      gl={{ antialias: true, alpha: true }}
    >
      <Studio />
      <directionalLight position={[-4, 3, -2]} intensity={0.6} color="#9fe0d3" />
      <StoryRig progress={progress} reduced={reduced} />
      <ContactShadows position={[0, -0.09, 0]} color="#000000" opacity={0.5} blur={2.4} scale={14} far={2} />
    </Canvas>
  )
}

export const todayIndex = TODAY
