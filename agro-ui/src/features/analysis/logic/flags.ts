import type { Assessment } from '../../../api/types'

/** An assessment that gives a warning: leaf decline/yellowing or a sign about water. */
export function isFlagged(a: Assessment): boolean {
  return !a.skipped && (a.water === 'su_stresi' || a.water === 'kontrol' || a.water === 'model_kuru'
    || a.canopy === 'sararma' || a.canopy === 'yaprak_kaybi')
}

export interface FlagRun {
  from: string
  to: string
  count: number
  canopy: Assessment['canopy']
  water: Assessment['water']
  items: Assessment[]
}

/**
 * Collects consecutive warnings that say the same thing into a single line (6–18 June, 5 observations).
 * If an assessed day without a warning comes in between, a new period starts; days that are not assessed
 * (skipped) do not split the period.
 */
export function flagRuns(assessments: Assessment[], key: (a: Assessment) => string = (a) => `${a.canopy}|${a.water}`): FlagRun[] {
  const out: FlagRun[] = []
  let cur: FlagRun | null = null
  for (const a of [...assessments].sort((x, y) => x.day.localeCompare(y.day))) {
    if (a.skipped) continue
    if (!isFlagged(a)) { cur = null; continue }
    if (cur && key(cur.items[0]) === key(a)) {
      cur.to = a.day; cur.count++; cur.items.push(a)
    } else {
      cur = { from: a.day, to: a.day, count: 1, canopy: a.canopy, water: a.water, items: [a] }
      out.push(cur)
    }
  }
  return out
}
