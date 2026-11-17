import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { WaterBalanceDay } from '../../api/types'
import { dayToTime, formatDate, timeToDay } from '../../labels'
import { COLORS, timeAxis } from './chartTheme'

/**
 * Kök bölgesindeki su açığı (eksilen su) ve stres eşiği. Açık eşiğin üstüne çıktığında bitki
 * su stresine girer. Çubuklar etkili yağış ve sulama.
 */
export function WaterBalanceChart({ days }: { days: WaterBalanceDay[] }) {
  const data = days.map((d) => ({
    t: dayToTime(d.day),
    dr: d.drMm,
    raw: d.rawMm,
    rain: d.pEffMm || null,
    irrigation: d.irrigationMm || null,
  }))
  return (
    <ResponsiveContainer width="100%" height={260}>
      <ComposedChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: -10 }}>
        <CartesianGrid stroke={COLORS.grid} vertical={false} />
        <XAxis {...timeAxis} />
        <YAxis unit=" mm" width={64} />
        <Tooltip labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
                 formatter={(v, name) => [`${Number(v).toFixed(0)} mm`, name]} />
        <Legend />
        <Bar dataKey="rain" name="Etkili yağış" fill={COLORS.rain} isAnimationActive={false} />
        <Bar dataKey="irrigation" name="Sulama (net)" fill={COLORS.irrigation} isAnimationActive={false} />
        <Line dataKey="raw" name="Stres eşiği" stroke={COLORS.raw} strokeDasharray="5 4" dot={false}
              isAnimationActive={false} />
        <Line dataKey="dr" name="Su açığı" stroke={COLORS.depletion} strokeWidth={2} dot={false}
              isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}
