import { useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { ContactShadows, Float } from '@react-three/drei'
import * as THREE from 'three'
import { Capsule } from './Capsule'
import { Studio } from './Studio'
import { useReducedMotion } from '../lib/useReducedMotion'

function Spinner({ reduced }) {
  const ref = useRef()
  useFrame((state, delta) => {
    if (!ref.current || reduced) return
    ref.current.rotation.y += delta * 0.35
    ref.current.rotation.x = THREE.MathUtils.damp(ref.current.rotation.x, state.pointer.y * 0.25, 3, delta)
  })
  return (
    <group ref={ref}>
      <Capsule colorA="#0f766e" colorB="#f4f4f2" radius={0.62} length={1.35} rotation-z={Math.PI / 2.6} />
    </group>
  )
}

export default function CapsuleHero() {
  const reduced = useReducedMotion()
  return (
    <Canvas shadows="percentage" dpr={[1, 2]} frameloop={reduced ? 'demand' : 'always'} camera={{ position: [0, 0.4, 7], fov: 35 }} gl={{ alpha: true }}>
      <Studio />
      <Float speed={reduced ? 0 : 1.6} rotationIntensity={0.25} floatIntensity={reduced ? 0 : 0.9}>
        <Spinner reduced={reduced} />
      </Float>
      <ContactShadows position={[0, -1.7, 0]} color="#3b3a36" opacity={0.25} blur={2.8} scale={10} far={4} />
    </Canvas>
  )
}
