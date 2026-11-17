import type { SeasonAnalysis } from '../../api/types'
import { formatDate, formatNumber } from '../../labels'

type Rec = NonNullable<SeasonAnalysis['recommendation']>

/** The worker writes the recommendation as a code and numbers; we build the sentence here. */
export function recommendationText(r: Rec): { title: string; detail: string; tone: 'good' | 'warn' | 'neutral' } {
  const deficit = `Kökteki su açığı ${formatNumber(r.drMm)} mm, stres eşiği ${formatNumber(r.rawMm)} mm.`
  switch (r.reason) {
    case 'stres':
      return { title: `Bugün sula: yaklaşık ${formatNumber(r.grossMm)} mm`, tone: 'warn',
               detail: `Bitki su stresinde. Net ${formatNumber(r.netMm)} mm kök bölgesine ulaşmalı. ${deficit}` }
    case 'yaklasan_stres':
      return { title: `${formatDate(r.targetDay)} günü sula: yaklaşık ${formatNumber(r.grossMm)} mm`, tone: 'neutral',
               detail: `O güne kadar sulama gerekmiyor. ${deficit}` }
    case 'yagmur_bekleniyor':
      return { title: 'Sulamayı ertele: yağmur bekleniyor', tone: 'good',
               detail: `Önümüzdeki günlerde ~${formatNumber(r.expectedRainMm)} mm yağış bekleniyor. ${deficit}` }
    case 'gerek_yok':
      return { title: 'Önümüzdeki 7 günde sulama gerekmiyor', tone: 'good', detail: deficit }
    case 'kesildi':
      return { title: 'Sulamayı kesebilirsin', tone: 'neutral', detail: 'Ürün olgunlaşmaya girdi.' }
    default:
      return { title: 'Sezon dışında', tone: 'neutral', detail: '' }
  }
}
