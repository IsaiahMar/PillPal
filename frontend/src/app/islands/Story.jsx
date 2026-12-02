import { useRef, useState } from 'react'
import { AnimatePresence, motion, useMotionValueEvent, useScroll, useSpring, useTransform } from 'motion/react'
import { Check, Pill } from 'lucide-react'
import { Scene3D, StoryScene } from '../../three/Scene3D'

// The four things that happen in a PillPal day, in order. Scroll drives the 3D camera through them.
const STEPS = [
  {
    title: 'Your whole week, in one box.',
    body: 'PillPal lays out every dose from Sunday to Saturday, the way a pill organizer does. Nothing to set up beyond your medicines.',
  },
  {
    title: 'Today opens by itself.',
    body: 'Open the app and this morning’s pills are already waiting, in the order you take them.',
  },
  {
    title: 'One tap, and it’s recorded.',
    body: 'Press Mark taken. Your pill count goes down by the right amount, and PillPal stops you from taking the same dose twice.',
  },
  {
    title: 'Your family can stop worrying.',
    body: 'Invite a family member and they can see that today’s doses are done, without calling to ask.',
  },
]

const ease = [0.22, 1, 0.36, 1]

function TakenCard() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 8 }}
      transition={{ duration: 0.45, ease }}
      className="w-72 rounded-2xl bg-white p-4 text-ink shadow-[0_24px_60px_-20px_rgb(0_0_0/0.55)]"
    >
      <div className="flex items-center gap-3">
        <span className="grid size-10 place-items-center rounded-full bg-ok text-white"><Check aria-hidden size={20} strokeWidth={3} /></span>
        <div className="leading-tight">
          <p className="font-semibold">Morning pills taken</p>
          <p className="text-sm text-ink-3">Recorded at 8:02 AM</p>
        </div>
      </div>
      <div className="mt-4 flex items-center justify-between border-t border-line pt-3 text-sm">
        <span className="text-ink-2">Metformin left</span>
        <span className="font-semibold tabular-nums">
          <motion.span initial={{ opacity: 1 }} animate={{ opacity: 0.35 }} transition={{ delay: 0.5 }} className="mr-2 line-through">28</motion.span>
          27
        </span>
      </div>
    </motion.div>
  )
}

function FamilyCard() {
  return (
    <motion.div
      initial={{ opacity: 0, y: -18 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.5, ease }}
      className="w-80 rounded-[22px] bg-white/95 p-3.5 text-ink shadow-[0_24px_60px_-20px_rgb(0_0_0/0.55)]"
    >
      <div className="flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-[10px] bg-brand text-white"><Pill aria-hidden size={18} /></span>
        <div className="min-w-0 leading-snug">
          <p className="flex justify-between gap-2 text-sm">
            <span className="font-semibold">PillPal</span>
            <span className="text-ink-3">now</span>
          </p>
          <p className="text-sm text-ink-2">Mom took all of today’s morning pills at 8:02 AM.</p>
        </div>
      </div>
    </motion.div>
  )
}

function Segment({ index, current, title, progress }) {
  const n = STEPS.length
  const width = useTransform(progress, [index / n, (index + 1) / n], ['0%', '100%'])
  return (
    <li className="h-1 overflow-hidden rounded-full bg-night-line" aria-current={current ? 'step' : undefined}>
      <motion.span className="block h-full rounded-full bg-mint" style={{ width }} />
      <span className="sr-only">{title}</span>
    </li>
  )
}

export default function Story() {
  const ref = useRef(null)
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end end'] })
  const progress = useSpring(scrollYProgress, { stiffness: 120, damping: 30, mass: 0.4 })
  const [step, setStep] = useState(0)
  useMotionValueEvent(scrollYProgress, 'change', (p) => setStep(Math.min(STEPS.length - 1, Math.floor(p * STEPS.length * 0.999))))

  return (
    <section ref={ref} id="how" aria-labelledby="story-title" className="relative scroll-mt-0 bg-night text-white" style={{ height: `${STEPS.length * 90 + 10}vh` }}>
      <div className="sticky top-0 h-[100dvh] overflow-hidden">
        {/* 3D stage: full bleed to the right edge, fading in from the text side */}
        <div aria-hidden="true" className="story-stage absolute inset-x-0 top-0 h-[56dvh] lg:inset-y-0 lg:left-[30%] lg:h-auto">
          <Scene3D>
            <StoryScene progress={progress} />
          </Scene3D>
          <div className="pointer-events-none absolute inset-0 flex items-start justify-center pt-24 lg:items-center lg:justify-end lg:pr-[6vw] lg:pt-0">
            <AnimatePresence>
              {step === 2 && <TakenCard key="taken" />}
              {step === 3 && <FamilyCard key="family" />}
            </AnimatePresence>
          </div>
        </div>

        <div className="container-app pointer-events-none relative z-10 flex h-full flex-col justify-end pb-10 lg:justify-center lg:pb-0">
        <div className="pointer-events-auto max-w-[26rem]">
          <h2 id="story-title" className="text-base font-semibold text-mint">How a day with PillPal goes</h2>

          <div className="relative mt-5 min-h-[12.5rem] sm:min-h-[11rem]">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={step}
                initial={{ opacity: 0, y: 22, filter: 'blur(6px)' }}
                animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
                exit={{ opacity: 0, y: -14, filter: 'blur(4px)' }}
                transition={{ duration: 0.5, ease }}
              >
                <p className="text-sm tabular-nums text-white/55">Step {step + 1} of {STEPS.length}</p>
                <h3 className="display mt-2 text-[clamp(1.9rem,3.6vw,2.9rem)] leading-[1.02] text-white">{STEPS[step].title}</h3>
                <p className="mt-4 max-w-md text-white/72">{STEPS[step].body}</p>
              </motion.div>
            </AnimatePresence>
          </div>

          {/* progress rail: one segment per step */}
          <ol className="mt-8 grid grid-cols-4 gap-2" aria-label="Story progress">
            {STEPS.map((s, i) => (
              <Segment key={i} index={i} current={i === step} title={s.title} progress={scrollYProgress} />
            ))}
          </ol>
        </div>
        </div>
      </div>
    </section>
  )
}
