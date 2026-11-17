import { Area, Bar, BarChart, CartesianGrid, ComposedChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis,
  YAxis } from 'recharts'
import type { WeatherDay } from '../../api/types'
import { dayToTime, formatDate, formatNumber, timeToDay } from '../../labels'
import { chartMargin, markerLabel, timeAxis, tooltipStyle, useChartColors, valueAxis } from './chartTheme'
import { FROST_C, HOT_DAY_C, monthly, weatherStats } from './logic/weather'

interface Props {
  weather: WeatherDay[]
  forecast: { issuedOn: string; days: WeatherDay[] } | null
  /** If the season is ongoing the forecast is shown; it has no meaning for a past season. */
  showForecast: boolean
  /** Crop coefficient (last day): to estimate the plant's consumption from the forecast ET₀. */
  kc: number | null
  window: { from: string; to: string }
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

const WEEKDAY = new Intl.DateTimeFormat('tr-TR', { weekday: 'short' })
const MONTH = new Intl.DateTimeFormat('tr-TR', { month: 'long', year: 'numeric' })

export function WeatherPanel({ weather, forecast, showForecast, kc, window, selectedDay, onSelectDay }: Props) {
  const stats = weatherStats(weather)
  const months = monthly(weather)
  return (
    <div className="weather">
      {showForecast && forecast && forecast.days.length > 0 && <ForecastStrip forecast={forecast} kc={kc} />}
      {weather.length === 0 ? <p className="muted">Bu sezon için hava verisi yok.</p> : (
        <>
          <WeatherChart weather={weather} hasTemps={stats.hasTemps} window={window} selectedDay={selectedDay} onSelectDay={onSelectDay} />
          <div className="stats">
            <Stat label="Toplam yağış" value={`${formatNumber(stats.rainMm)} mm`}
                  hint={stats.wettestDay ? `en yağışlı: ${formatDate(stats.wettestDay.day)}, ${formatNumber(stats.wettestDay.precipMm)} mm` : undefined} />
            <Stat label="Havanın su talebi" value={`${formatNumber(stats.et0Mm)} mm`}
                  hint={stats.et0Mm > stats.rainMm ? `yağıştan ${formatNumber(stats.et0Mm - stats.rainMm)} mm fazla` : 'yağış talebi karşıladı'} />
            {stats.hasTemps && <Stat label={`Sıcak gün (≥${HOT_DAY_C}°C)`} value={String(stats.hotDays)} />}
            {stats.hasTemps && <Stat label={`Don (<${FROST_C}°C)`} value={`${stats.frostDays} gün`} />}
          </div>
          <table className="months">
            <thead>
              <tr>
                <th>Ay</th><th>Yağış</th><th>Yağışlı gün</th><th>Havanın su talebi</th>
                {stats.hasTemps && <><th>Ort. en yüksek</th><th>Ort. en düşük</th></>}
              </tr>
            </thead>
            <tbody>
              {months.map((m) => (
                <tr key={m.month}>
                  <td>{MONTH.format(new Date(m.month + '-01'))}</td>
                  <td>
                    <span className="bar-cell" style={{ width: `${Math.min(100, m.rainMm)}px` }} />
                    {formatNumber(m.rainMm)} mm
                  </td>
                  <td>{m.rainyDays}</td>
                  <td>{formatNumber(m.et0Mm)} mm</td>
                  {stats.hasTemps && <><td>{formatNumber(m.avgTmax)}°C</td><td>{formatNumber(m.avgTmin)}°C</td></>}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">
            "Havanın su talebi" (ET₀), sıcaklık, rüzgâr, nem ve güneşe göre havanın topraktan ve bitkiden
            çekmek istediği sudur. Yağıştan büyükse aradaki fark ya topraktaki birikmiş sudan ya da sulamadan
            karşılanır.
          </p>
        </>
      )}
    </div>
  )
}

function ForecastStrip({ forecast, kc }: { forecast: { issuedOn: string; days: WeatherDay[] }; kc: number | null }) {
  const rain = forecast.days.reduce((a, d) => a + d.precipMm, 0)
  const use = kc != null ? forecast.days.reduce((a, d) => a + d.et0Mm * kc, 0) : null
  return (
    <div className="forecast">
      <div className="forecast-head">
        <strong>Önümüzdeki {forecast.days.length} gün</strong>
        <span className="muted small">
          {formatNumber(rain)} mm yağış bekleniyor
          {use != null && ` · bitki yaklaşık ${formatNumber(use)} mm su tüketecek`}
          {use != null && (rain >= use ? ' → yağış yetecek gibi' : ' → topraktaki sudan karşılanacak')}
        </span>
      </div>
      <div className="forecast-days">
        {forecast.days.map((d) => (
          <div key={d.day} className={`forecast-day${d.precipMm >= 1 ? ' is-rainy' : ''}`}>
            <div className="small muted">{WEEKDAY.format(new Date(d.day))} {d.day.slice(8)}</div>
            <div className="forecast-icon" aria-hidden>{d.precipMm >= 5 ? '🌧' : d.precipMm >= 1 ? '🌦' : '☀️'}</div>
            {d.tmaxC != null && <div><strong>{formatNumber(d.tmaxC)}°</strong> <span className="muted">{formatNumber(d.tminC)}°</span></div>}
            <div className="small">{d.precipMm >= 0.5 ? `${formatNumber(d.precipMm, 1)} mm` : 'yağış yok'}</div>
          </div>
        ))}
      </div>
      <div className="muted small">{formatDate(forecast.issuedOn)} tahmini</div>
    </div>
  )
}

function WeatherChart({ weather, hasTemps, window, selectedDay, onSelectDay }:
  { weather: WeatherDay[]; hasTemps: boolean; window: { from: string; to: string }; selectedDay: string | null; onSelectDay: (d: string) => void }) {
  const c = useChartColors()
  const x = timeAxis(dayToTime(window.from), dayToTime(window.to), c)
  const click = (s: unknown) => { const t = Number((s as { activeLabel?: number }).activeLabel); if (Number.isFinite(t)) onSelectDay(timeToDay(t)) }
  const data = weather.map((d) => ({
    t: dayToTime(d.day),
    temp: d.tminC != null && d.tmaxC != null ? [d.tminC, d.tmaxC] : null,
    rain: d.precipMm >= 0.5 ? d.precipMm : null,
  }))
  return (
    <>
      {hasTemps && (
        <figure className="small-chart">
          <figcaption><strong>Sıcaklık</strong> <span className="muted small">(°C) · bant: günün en düşüğü ile en yükseği arası</span></figcaption>
          <ResponsiveContainer width="100%" height={190}>
            <ComposedChart data={data} margin={chartMargin} onClick={click}>
              <CartesianGrid stroke={c.grid} vertical={false} />
              <XAxis {...x} />
              <YAxis {...valueAxis(c)} tickFormatter={(v: number) => `${v}°`} />
              <Tooltip {...tooltipStyle(c)} labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
                       formatter={(v) => [Array.isArray(v) ? `${formatNumber(Number(v[0]))}° / ${formatNumber(Number(v[1]))}°` : String(v), 'En düşük / en yüksek']} />
              <ReferenceLine y={0} stroke={c.frost} label={{ ...markerLabel('don', c.frost), position: 'insideLeft' }} />
              <Area dataKey="temp" name="Sıcaklık" stroke={c.temp} strokeWidth={1} fill={c.temp} fillOpacity={0.25}
                    isAnimationActive={false} />
              {selectedDay && <ReferenceLine x={dayToTime(selectedDay)} stroke={c.ink} strokeOpacity={0.6} />}
            </ComposedChart>
          </ResponsiveContainer>
        </figure>
      )}
      <figure className="small-chart">
        <figcaption><strong>Yağış</strong> <span className="muted small">(mm/gün)</span></figcaption>
        <ResponsiveContainer width="100%" height={130}>
          <BarChart data={data} margin={{ ...chartMargin, top: 4 }} onClick={click}>
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis {...x} />
            <YAxis {...valueAxis(c)} />
            <Tooltip {...tooltipStyle(c)} labelFormatter={(t) => formatDate(timeToDay(Number(t)))}
                     formatter={(v) => [`${formatNumber(Number(v), 1)} mm`, 'Yağış']} />
            <Bar dataKey="rain" name="Yağış" fill={c.water} barSize={3} radius={[2, 2, 0, 0]} isAnimationActive={false} />
            {selectedDay && <ReferenceLine x={dayToTime(selectedDay)} stroke={c.ink} strokeOpacity={0.6} />}
          </BarChart>
        </ResponsiveContainer>
      </figure>
    </>
  )
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="stat">
      <div className="muted small">{label}</div>
      <div className="stat-value">{value}</div>
      {hint && <div className="muted small">{hint}</div>}
    </div>
  )
}
