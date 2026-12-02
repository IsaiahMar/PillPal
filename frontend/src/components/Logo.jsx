import CapsuleDot from './CapsuleDot'

export default function Logo({ className = '' }) {
  return (
    <span className={`inline-flex items-center gap-2.5 text-lg font-bold tracking-tight text-ink ${className}`}>
      <CapsuleDot colors={{ a: '#0f766e', b: '#ffffff' }} size={1.05} />
      PillPal
    </span>
  )
}
