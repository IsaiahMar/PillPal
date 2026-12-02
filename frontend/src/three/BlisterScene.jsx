import { useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { ContactShadows, RoundedBox, useCursor } from '@react-three/drei'
import * as THREE from 'three'
import { Capsule } from './Capsule'
import { Studio } from './Studio'
import { capsuleFor } from '../lib/colors'
import { useReducedMotion } from '../lib/useReducedMotion'

const RING = { due: '#f59e0b', missed: '#dc2626', taken: '#16a34a' }
const LABEL = { due: 'Take now', missed: 'Missed', taken: 'Taken', upcoming: 'Later' }
const GAP_X = 1.8
const GAP_Z = 1.75

function Blister({ dose, position, index, reduced, onSelect, anchorRef }) {
  const cap = capsuleFor(dose.medication_id)
  const capsule = useRef()
  const dome = useRef()
  const ring = useRef()
  const hole = useRef()
  const [hovered, setHovered] = useState(false)
  useCursor(hovered)
  const invalidate = useThree((s) => s.invalidate)

  const taken = dose.status === 'taken'
  // p: 0 = capsule sealed in the blister, 1 = pushed out through the foil.
  const anim = useRef({ p: taken ? 1 : 0 })
  useEffect(() => invalidate(), [dose.status, invalidate])

  useFrame((state, delta) => {
    const a = anim.current
    const target = taken ? 1 : 0
    a.p = reduced ? target : THREE.MathUtils.damp(a.p, target, 6, delta)
    const t = state.clock.elapsedTime
    const due = dose.status === 'due' && !reduced

    const c = capsule.current
    if (c) {
      const bob = due ? Math.sin(t * 2.2 + index) * 0.07 : 0
      c.position.y = 0.4 + bob + a.p * 1.6
      const s = Math.max(1 - a.p, 0.0001)
      c.scale.setScalar(s)
      c.visible = s > 0.02
      c.rotation.y = due ? Math.sin(t * 1.1 + index) * 0.3 : 0
    }
    if (dome.current) {
      // A pushed-out blister is crushed flat.
      dome.current.scale.y = 0.74 - a.p * 0.46
      dome.current.material.opacity = (hovered ? 0.42 : 0.3) - a.p * 0.12
    }
    if (hole.current) hole.current.material.opacity = a.p * 0.55
    if (ring.current && due) ring.current.material.emissiveIntensity = 0.35 + Math.sin(t * 2.4) * 0.2
  })

  return (
    <group
      position={position}
      onPointerOver={(e) => (e.stopPropagation(), setHovered(true))}
      onPointerOut={() => setHovered(false)}
      onClick={(e) => (e.stopPropagation(), onSelect?.(dose.id))}
    >
      <group ref={capsule}>
        <Capsule colorA={cap.a} colorB={cap.b} rotation-z={Math.PI / 2} />
      </group>

      {/* clear plastic bubble */}
      <mesh ref={dome} position-y={0.04} scale={[0.72, 0.74, 0.46]}>
        <sphereGeometry args={[1, 48, 24, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshPhysicalMaterial
          color="#ffffff"
          transparent
          opacity={0.3}
          roughness={0.04}
          clearcoat={1}
          clearcoatRoughness={0.02}
          depthWrite={false}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* torn foil, visible once the pill is out */}
      <mesh ref={hole} rotation-x={-Math.PI / 2} position-y={0.012} scale={[0.6, 0.36, 1]}>
        <circleGeometry args={[1, 40]} />
        <meshBasicMaterial color="#8a877f" transparent opacity={0} />
      </mesh>

      {RING[dose.status] && (
        <mesh ref={ring} rotation-x={-Math.PI / 2} position-y={0.03} scale={[0.82, 0.56, 1]}>
          <torusGeometry args={[1, 0.055, 12, 72]} />
          <meshStandardMaterial
            color={RING[dose.status]}
            emissive={RING[dose.status]}
            emissiveIntensity={0.15}
            roughness={0.35}
          />
        </mesh>
      )}

      {/* where this blister's label is pinned (see LabelTracker) */}
      <group ref={anchorRef} position={[0, 0, 0.8]} />
    </group>
  )
}

function Tilt({ reduced, children }) {
  const ref = useRef()
  useFrame((state, delta) => {
    if (!ref.current || reduced) return
    ref.current.rotation.y = THREE.MathUtils.damp(ref.current.rotation.y, state.pointer.x * 0.14, 3, delta)
    ref.current.rotation.x = THREE.MathUtils.damp(ref.current.rotation.x, -state.pointer.y * 0.08, 3, delta)
  })
  return <group ref={ref}>{children}</group>
}

/** Pins each DOM label to its blister by projecting the 3D anchor to screen space. */
function LabelTracker({ anchors, labels }) {
  const v = useMemo(() => new THREE.Vector3(), [])
  useFrame(({ camera, size }) => {
    for (const id of Object.keys(labels.current)) {
      const el = labels.current[id]
      const anchor = anchors.current[id]
      if (!el || !anchor) continue
      anchor.getWorldPosition(v).project(camera)
      const x = (v.x * 0.5 + 0.5) * size.width
      const y = (-v.y * 0.5 + 0.5) * size.height
      el.style.transform = `translate(-50%, -50%) translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`
      el.style.opacity = '1'
    }
  })
  return null
}

/** Scale the tray so it fills the stage at any screen size. */
function Fit({ width, depth, children }) {
  const viewport = useThree((s) => s.viewport)
  // The camera looks down at ~50deg, so depth appears foreshortened; leave room for labels.
  const scale = Math.min((viewport.width * 0.84) / width, (viewport.height * 0.8) / (depth * 0.82 + 0.9), 1.7)
  return <group scale={scale} position-z={-0.15 * scale}>{children}</group>
}

const refSetter = (map, id) => (el) => {
  if (el) map.current[id] = el
  else delete map.current[id]
}

export default function BlisterScene({ doses, onSelect }) {
  const reduced = useReducedMotion()
  const anchors = useRef({})
  const labels = useRef({})
  const n = doses.length
  const rows = Math.ceil(n / 4)
  const cols = Math.ceil(n / rows)
  const width = cols * GAP_X + 0.5
  const depth = rows * GAP_Z + 0.5

  const positions = doses.map((_, i) => {
    const r = Math.floor(i / cols)
    const c = i % cols
    return [(c - (cols - 1) / 2) * GAP_X, 0, (r - (rows - 1) / 2) * GAP_Z]
  })

  return (
    <div className="relative h-full w-full">
      <Canvas
        shadows="percentage"
        dpr={[1, 2]}
        frameloop={reduced ? 'demand' : 'always'}
        camera={{ position: [0, 5.4, 4.6], fov: 32 }}
        gl={{ antialias: true, alpha: true }}
      >
        <Studio />
        <Tilt reduced={reduced}>
          <Fit width={width} depth={depth}>
            <RoundedBox args={[width, 0.14, depth]} radius={0.07} smoothness={4} position-y={-0.07} receiveShadow>
              <meshStandardMaterial color="#e9e8e4" metalness={0.7} roughness={0.38} />
            </RoundedBox>
            {doses.map((d, i) => (
              <Blister
                key={d.id}
                dose={d}
                index={i}
                position={positions[i]}
                reduced={reduced}
                onSelect={onSelect}
                anchorRef={refSetter(anchors, d.id)}
              />
            ))}
          </Fit>
        </Tilt>
        <ContactShadows position={[0, -0.16, 0]} color="#3b3a36" opacity={0.25} blur={2.6} scale={18} far={3} />
        <LabelTracker anchors={anchors} labels={labels} />
      </Canvas>

      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        {doses.map((d) => (
          <div
            key={d.id}
            ref={refSetter(labels, d.id)}
            className={`blister-label blister-label-${d.status}`}
            style={{ position: 'absolute', left: 0, top: 0, opacity: 0 }}
          >
            <strong>{d.local_time}</strong>
            <span>{LABEL[d.status]}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
