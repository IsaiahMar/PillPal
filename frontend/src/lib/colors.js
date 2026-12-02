// Each medicine gets one capsule colour, used in the 3D blister and in every list,
// so "the blue one" means the same pill everywhere. Muted, pharmaceutical tones.
export const CAPSULES = [
  { name: 'teal', a: '#0f766e', b: '#f4f4f2' },
  { name: 'blue', a: '#2563eb', b: '#f4f4f2' },
  { name: 'amber', a: '#d97706', b: '#f4f4f2' },
  { name: 'red', a: '#c2410c', b: '#f4f4f2' },
  { name: 'violet', a: '#6d28d9', b: '#f4f4f2' },
  { name: 'slate', a: '#475569', b: '#f4f4f2' },
]

export const capsuleFor = (medicationId) => CAPSULES[medicationId % CAPSULES.length]
