import { capsuleFor } from '../lib/colors'

/** Flat two-tone capsule mark in the medicine's colour. */
export default function CapsuleDot({ medicationId, colors, size = 1, className = '' }) {
  const c = colors ?? capsuleFor(medicationId)
  return (
    <span
      aria-hidden="true"
      className={`inline-block shrink-0 rounded-full ${className}`}
      style={{
        width: `${1.75 * size}rem`,
        height: `${0.8 * size}rem`,
        transform: 'rotate(-30deg)',
        background: `linear-gradient(90deg, ${c.a} 0 50%, ${c.b} 50% 100%)`,
        boxShadow: `inset 0 0 0 1px ${c.a}`,
      }}
    />
  )
}
