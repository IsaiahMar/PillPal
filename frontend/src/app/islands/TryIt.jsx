import { useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Check, RotateCcw, Undo2 } from 'lucide-react'
import CapsuleDot from '../../components/CapsuleDot'

// Made-up medicines for the landing-page demo. Nothing here talks to the server.
const START = [
  { id: 1, med: 0, name: 'Lisinopril', dose: '10 mg', time: '8:00 AM', left: 24 },
  { id: 2, med: 2, name: 'Metformin', dose: '500 mg', time: '8:00 AM', left: 28 },
  { id: 3, med: 1, name: 'Vitamin D', dose: '1000 IU', time: '9:00 AM', left: 61 },
]
const ease = [0.22, 1, 0.36, 1]
const nowLabel = () => new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })

function Ring({ value }) {
  const r = 22
  const c = 2 * Math.PI * r
  return (
    <svg viewBox="0 0 52 52" className="size-14 -rotate-90" aria-hidden="true">
      <circle cx="26" cy="26" r={r} fill="none" stroke="var(--color-line)" strokeWidth="5" />
      <motion.circle
        cx="26" cy="26" r={r} fill="none" stroke="var(--color-brand)" strokeWidth="5" strokeLinecap="round"
        strokeDasharray={c}
        initial={false}
        animate={{ strokeDashoffset: c * (1 - value) }}
        transition={{ duration: 0.7, ease }}
      />
    </svg>
  )
}

function Count({ value }) {
  return (
    <span className="relative inline-flex h-5 overflow-hidden tabular-nums">
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span key={value} initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '-100%' }} transition={{ duration: 0.35, ease }}>
          {value}
        </motion.span>
      </AnimatePresence>
    </span>
  )
}

function Row({ d, onTake, onUndo }) {
  const [warning, setWarning] = useState('')
  const taken = Boolean(d.takenAt)
  return (
    <motion.li layout className="px-5 py-4">
      <div className="flex items-center gap-4">
        <span className="relative grid size-10 shrink-0 place-items-center">
          <AnimatePresence mode="popLayout" initial={false}>
            {taken ? (
              <motion.span
                key="check"
                initial={{ scale: 0, rotate: -40 }}
                animate={{ scale: 1, rotate: 0 }}
                exit={{ scale: 0 }}
                transition={{ type: 'spring', stiffness: 500, damping: 22 }}
                className="grid size-9 place-items-center rounded-full bg-ok text-white"
              >
                <Check aria-hidden size={18} strokeWidth={3} />
              </motion.span>
            ) : (
              <motion.span key="pill" initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0, y: -18, opacity: 0 }} transition={{ duration: 0.3, ease }}>
                <CapsuleDot medicationId={d.med} />
              </motion.span>
            )}
          </AnimatePresence>
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold">
            {d.name} <span className="font-normal text-ink-3">{d.dose}</span>
          </p>
          <p className="flex gap-1 text-sm text-ink-3">
            {taken ? `Taken at ${d.takenAt},` : `${d.time},`} <Count value={d.left} /> left
          </p>
        </div>
        {taken ? (
          <div className="flex gap-1">
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setWarning(`You already took this dose at ${d.takenAt}.`)}>
              Take again
            </button>
            <button type="button" className="btn btn-sm btn-ghost" aria-label={`Undo ${d.name}`} onClick={() => { setWarning(''); onUndo(d.id) }}>
              <Undo2 aria-hidden size={15} />
            </button>
          </div>
        ) : (
          <button type="button" className="btn btn-sm btn-primary" onClick={() => onTake(d.id)}>Mark taken</button>
        )}
      </div>
      <AnimatePresence initial={false}>
        {warning && (
          <motion.p
            role="alert"
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden"
          >
            <span className="notice notice-warn mt-3 block">{warning} PillPal won’t record it twice.</span>
          </motion.p>
        )}
      </AnimatePresence>
    </motion.li>
  )
}

export default function TryIt() {
  const [doses, setDoses] = useState(START)
  const taken = doses.filter((d) => d.takenAt).length
  const take = (id) => setDoses((ds) => ds.map((d) => (d.id === id ? { ...d, takenAt: nowLabel(), left: d.left - 1 } : d)))
  const undo = (id) => setDoses((ds) => ds.map((d) => (d.id === id ? { ...d, takenAt: null, left: d.left + 1 } : d)))

  return (
    <div className="panel overflow-hidden shadow-[0_40px_80px_-40px_rgb(13_27_26/0.35)]">
      <div className="flex items-center gap-4 border-b border-line px-5 py-4">
        <div className="relative">
          <Ring value={taken / doses.length} />
          <span className="absolute inset-0 grid place-items-center text-sm font-bold tabular-nums">{taken}/{doses.length}</span>
        </div>
        <div className="flex-1 leading-tight">
          <p className="font-semibold">This morning</p>
          <p className="text-sm text-ink-3" aria-live="polite">
            {taken === doses.length ? 'All done. See you this evening.' : `${doses.length - taken} still to take`}
          </p>
        </div>
        {taken > 0 && (
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => setDoses(START)}>
            <RotateCcw aria-hidden size={15} /> Reset
          </button>
        )}
      </div>
      <ul className="divide-y divide-line">
        {doses.map((d) => <Row key={d.id} d={d} onTake={take} onUndo={undo} />)}
      </ul>
    </div>
  )
}
