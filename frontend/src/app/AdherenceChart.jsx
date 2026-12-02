import { useState } from 'react'

const WEEKDAY = new Intl.DateTimeFormat([], { weekday: 'short' })
const LONG = new Intl.DateTimeFormat([], { weekday: 'long', month: 'short', day: 'numeric' })
const asDate = (iso) => new Date(iso + 'T12:00:00')

/**
 * Share of scheduled doses taken, per day (single series, so no legend: the title names it).
 * Built to the dataviz rules: one validated hue, thin bars with a 4px rounded top on a shared
 * baseline, recessive grid, per-bar hover/focus tooltip, and a table for screen readers.
 */
export default function AdherenceChart({ days }) {
  const [hover, setHover] = useState(null)
  const withData = days.filter((d) => d.scheduled > 0)
  const taken = withData.reduce((n, d) => n + d.taken, 0)
  const scheduled = withData.reduce((n, d) => n + d.scheduled, 0)
  const pct = scheduled ? Math.round((taken / scheduled) * 100) : null

  const H = 112 // plot height in px
  return (
    <section className="panel" aria-labelledby="adh-title">
      <div className="panel-head">
        <h2 id="adh-title" className="panel-title">Doses taken, last 7 days</h2>
      </div>
      <div className="px-5 pb-5 pt-4">
        <p className="flex items-baseline gap-2">
          <span className="text-[2rem] font-bold leading-none tabular-nums">{pct === null ? '–' : `${pct}%`}</span>
          <span className="text-sm text-ink-3">{scheduled ? `${taken} of ${scheduled} doses` : 'No doses recorded yet'}</span>
        </p>

        <div className="relative mt-5" aria-hidden="true">
          {/* recessive grid: 0, 50, 100% */}
          {[0, 0.5, 1].map((g) => (
            <div key={g} className="absolute inset-x-0 border-t border-dashed border-line" style={{ bottom: g * H }} />
          ))}
          <div className="relative grid grid-cols-7 items-end gap-2" style={{ height: H }}>
            {days.map((d, i) => {
              const ratio = d.scheduled ? d.taken / d.scheduled : 0
              const empty = d.scheduled === 0
              return (
                <button
                  key={d.date}
                  type="button"
                  tabIndex={-1}
                  className="group relative flex h-full items-end justify-center"
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(null)}
                >
                  {empty ? (
                    <span className="mb-0 h-1 w-3/5 max-w-7 rounded-full bg-line" />
                  ) : (
                    <span
                      className="w-3/5 max-w-7 rounded-t-[4px] bg-chart transition-[height] duration-700 ease-out group-hover:brightness-110"
                      style={{ height: Math.max(4, ratio * H) }}
                    />
                  )}
                  {hover === i && (
                    <span className="pointer-events-none absolute bottom-full z-10 mb-2 whitespace-nowrap rounded-lg bg-ink px-2.5 py-1.5 text-xs text-white shadow-lg">
                      <span className="block font-semibold">{LONG.format(asDate(d.date))}</span>
                      {empty ? 'No doses recorded' : `${d.taken} of ${d.scheduled} taken`}
                    </span>
                  )}
                </button>
              )
            })}
          </div>
          <div className="mt-2 grid grid-cols-7 gap-2 text-center text-xs text-ink-3">
            {days.map((d, i) => (
              <span key={d.date} className={i === days.length - 1 ? 'font-semibold text-ink' : ''}>
                {i === days.length - 1 ? 'Today' : WEEKDAY.format(asDate(d.date))}
              </span>
            ))}
          </div>
        </div>

        <table className="sr-only">
          <caption>Doses taken per day, last 7 days</caption>
          <thead><tr><th>Day</th><th>Taken</th><th>Scheduled</th></tr></thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.date}><td>{LONG.format(asDate(d.date))}</td><td>{d.taken}</td><td>{d.scheduled}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
