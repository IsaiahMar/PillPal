import { useMemo } from 'react'
import * as THREE from 'three'

/** A two-tone gel capsule: colour A on one half, colour B on the other, with a crisp seam. */
export function useCapsuleGeometry(colorA, colorB, radius = 0.3, length = 0.62) {
  return useMemo(() => {
    // Many height segments keep the colour seam sharp instead of a long gradient.
    const g = new THREE.CapsuleGeometry(radius, length, 12, 40, 40)
    const pos = g.attributes.position
    const a = new THREE.Color(colorA)
    const b = new THREE.Color(colorB)
    const colors = new Float32Array(pos.count * 3)
    for (let i = 0; i < pos.count; i++) {
      const c = pos.getY(i) >= 0 ? a : b
      colors[i * 3] = c.r
      colors[i * 3 + 1] = c.g
      colors[i * 3 + 2] = c.b
    }
    g.setAttribute('color', new THREE.BufferAttribute(colors, 3))
    return g
  }, [colorA, colorB, radius, length])
}

export function Capsule({ colorA, colorB, radius, length, ...props }) {
  const geometry = useCapsuleGeometry(colorA, colorB, radius, length)
  return (
    <mesh geometry={geometry} castShadow {...props}>
      <meshPhysicalMaterial vertexColors roughness={0.26} clearcoat={1} clearcoatRoughness={0.06} />
    </mesh>
  )
}
