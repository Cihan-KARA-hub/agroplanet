import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { eventsApi, fieldsApi, seasonsApi } from '../../api/endpoints'
import type { SeasonAnalysis } from '../../api/types'
import { useResource } from '../../hooks/useResource'
import { Badge, Card, ErrorBox, Loading } from '../../components/ui'
import { CROP_LABELS, DETECTION_LABELS, EVENT_LABELS, STEP_STATUS_LABELS, formatDate, formatNumber } from '../../labels'
import { GreennessChart } from './GreennessChart'
import { SeasonStrip } from './SeasonStrip'
import { ChartCard } from './chartTheme'
import { greennessHeadline, leavesHeadline, seasonStory, waterHeadline, weatherHeadline } from './logic/stories'
import { RadarChart } from './RadarChart'
import { DiseaseStrips } from './DiseaseStrips'
import { DayExplorer } from './DayExplorer'
import { PlantStatus } from './PlantStatus'
import { WaterStatus } from './WaterStatus'
import { WeatherPanel } from './WeatherPanel'
import { recommendationText } from './recommendationText'
import { inSeason, seasonTotals } from './logic/water'

/** All analyses of a season: satellite, map, water balance, radar, disease; switching between past seasons. */
export function SeasonAnalysisPage() {
  const seasonId = Number(useParams().id)
  const analysis = useResource(() => seasonsApi.analysis(seasonId), [seasonId])
  const a = analysis.data
  const fieldId = a?.season.fieldId
  const field = useResource(() => (fieldId ? fieldsApi.get(fieldId) : Promise.resolve(null)), [fieldId])
  const siblings = useResource(() => (fieldId ? seasonsApi.listForField(fieldId) : Promise.resolve([])), [fieldId])
  const events = useResource(() => (fieldId ? eventsApi.listForField(fieldId) : Promise.resolve([])), [fieldId])
  const [picked, setPicked] = useState<string | null>(null)
  const navigate = useNavigate()

  const windowEvents = useMemo(
    () => (events.data ?? []).filter((e) => a && e.day >= a.window.from && e.day <= a.window.to),
    [events.data, a],
  )

  // Default day: the last clear satellite day (or the last day of the water balance if none).
  const defaultDay = useMemo(() => {
    if (!a) return null
    const end = a.season.harvestDate ?? a.season.expectedEnd ?? a.window.to
    const clear = a.optical.filter((o) => o.ndvi != null)
    const inSeason = clear.filter((o) => o.day <= end)
    return (inSeason.at(-1) ?? clear.at(-1))?.day ?? a.waterBalance.at(-1)?.day ?? null
  }, [a])
  const selectedDay = picked ?? defaultDay
  const setSelectedDay = setPicked

  if (analysis.loading && !a) return <Loading />
  if (analysis.error || !a) return <ErrorBox error={analysis.error ?? new Error('Sezon bulunamadı')} />
  const s = a.season
  const processed = a.lastRun != null

  return (
    <>
      <div className="page-header">
        <div>
          <Link to={`/fields/${s.fieldId}`} className="muted small">← {a.fieldName}</Link>
          <h1>
            {CROP_LABELS[s.crop]} · {formatDate(s.plantingDate)} – {formatDate(s.harvestDate ?? s.expectedEnd)}
            {' '}{s.open ? <Badge tone="good">devam ediyor</Badge> : <Badge>tamamlandı</Badge>}
          </h1>
        </div>
        {siblings.data && siblings.data.length > 0 && (
          <label className="inline">
            Sezon
            <select value={s.id} onChange={(e) => navigate(`/seasons/${e.target.value}`)}>
              {siblings.data.map((o) => (
                <option key={o.id} value={o.id}>
                  {CROP_LABELS[o.crop]} {o.plantingDate.slice(0, 4)}–{(o.harvestDate ?? o.expectedEnd ?? '…').slice(0, 4)}
                </option>
              ))}
            </select>
            {siblings.data.length === 1 && (
              <Link to={`/fields/${s.fieldId}`} className="small">geçmiş sezon ekle</Link>
            )}
          </label>
        )}
      </div>

      <RunStatus a={a} />
      {!processed ? null : (
        <>
          <section className="story">
            <div className="story-text">
              {seasonStory(a).map((t, i) => <p key={i}>{t}</p>)}
            </div>
            <SeasonStrip a={a} events={windowEvents} selectedDay={selectedDay} onSelectDay={setSelectedDay} />
          </section>

          {a.recommendation && <RecommendationCard rec={a.recommendation} />}
          <SummaryCards a={a} normalYield={s.normalYieldKgDa} actualYield={s.actualYieldKgDa} />

          <ChartCard title="Tarlayı gün gün gez"
                     howto="Bir gün seç: harita, o günkü uydu görüntüsünü ve o günün su ve hava durumunu gösterir. Aşağıdaki grafiklerde bir noktaya tıklamak da buraya o günü getirir.">
            {field.data && (
              <DayExplorer field={field.data} images={a.images} optical={a.optical} weather={a.weather}
                           waterBalance={a.waterBalance} assessments={a.assessments} window={a.window}
                           selectedDay={selectedDay}
                           onSelectDay={setSelectedDay} />
            )}
          </ChartCard>

          <ChartCard title="Bitki nasıl gelişti?" headline={greennessHeadline(a)}
                     howto="Çizgi tarlanın ortalama yeşilliği (NDVI): 0 çıplak toprak, 0,8 ve üstü sık ve sağlıklı bitki. Açık bant tarlanın en zayıf ve en iyi kısımları arasındaki farktır; bant genişliyorsa tarla eşit gelişmiyor.">
            <GreennessChart optical={a.optical} events={windowEvents} window={a.window}
                            peak={a.summary?.peak ?? null} senescence={a.summary?.senescence ?? null}
                            selectedDay={selectedDay} onSelectDay={setSelectedDay} />
          </ChartCard>

          <ChartCard title="Yapraklar azalıyor mu, sararıyor mu?" headline={leavesHeadline(a)}
                     howto="Sol: metrekaredeki yaprak miktarı (yaprak alanı). Sağ: yaprakların ne kadar yeşil olduğu (klorofil). Yaprak azalıp yeşil kalıyorsa dolu, yatma ya da zararlı; yaprak durup sararıyorsa azot eksikliği, hastalık ya da olgunlaşma düşünülür.">
            <PlantStatus crop={s.crop} window={a.window} optical={a.optical} assessments={a.assessments}
                         selectedDay={selectedDay} onSelectDay={setSelectedDay} />
          </ChartCard>

          <ChartCard title="Toprakta bitkinin alabileceği su ne kadar?" headline={waterHeadline(a)}
                     howto="Mavi çizgi kök bölgesinde bitkinin alabileceği suyun yüzdesi (FAO-56 su dengesi). Kırmızı alan stres bölgesi: mavi çizgi bu alana indiğinde bitki su sıkıntısı çeker. Alttaki çubuklar toprağa giren yağış (mavi) ve sulama (turuncu), mm.">
            <WaterStatus days={a.waterBalance} crop={s.crop} senescence={a.summary?.senescence ?? null}
                         window={a.window} selectedDay={selectedDay} onSelectDay={setSelectedDay} />
          </ChartCard>

          <ChartCard title="Hava nasıldı?" headline={weatherHeadline(a)}
                     howto={a.weather.some((d) => d.tmaxC != null)
                       ? 'Üstte günlük en düşük–en yüksek sıcaklık bandı; 0 °C çizgisinin altı don. Altta günlük yağış (mm).'
                       : 'Çubuklar günlük yağış (mm). Aylık tabloda yağışı havanın su talebiyle karşılaştırabilirsin.'}>
            <WeatherPanel weather={a.weather} forecast={a.forecast} showForecast={s.open} window={a.window}
                          kc={a.waterBalance.filter(inSeason).at(-1)?.kc ?? null} selectedDay={selectedDay} onSelectDay={setSelectedDay} />
          </ChartCard>

          {a.disease.length > 0 && (
            <ChartCard title="Hastalık için hava uygun muydu?"
                       howto={a.summary?.floweringFrom
                         ? `Renkli günler o hastalık için havanın elverişli olduğu günlerdir. Başak yanıklığı yalnızca tahmini çiçeklenmede (${formatDate(a.summary.floweringFrom)} – ${formatDate(a.summary.floweringTo)}) aranır.`
                         : 'Renkli günler o hastalık için havanın elverişli olduğu günlerdir; hastalığın olduğu anlamına gelmez.'}>
              <DiseaseStrips disease={a.disease} window={a.window} />
            </ChartCard>
          )}

          <ChartCard title="Model ne gördü, sahada ne oldu">
            <ModelVsField a={a} events={windowEvents} />
          </ChartCard>

          {a.radar.length > 0 && (
            <details className="acard advanced">
              <summary>Gelişmiş: radar ile toprak yüzeyi ıslaklığı</summary>
              <RadarChart radar={a.radar} detections={a.detections} window={a.window} />
              <p className="howto">
                Sentinel-1 radarı bulut olsa da görür. Çizgi, toprak yüzeyinin o tarlanın normaline göre ne kadar
                ıslak olduğudur (0 = normal, artı = ıslak). Yağışsız bir günde ani ıslanma sulama olabilir.
              </p>
            </details>
          )}
        </>
      )}
    </>
  )
}

function RunStatus({ a }: { a: SeasonAnalysis }) {
  if (!a.lastRun) {
    return (
      <Card>
        <p>
          Bu sezon henüz işlenmedi. Analiz motorunu çalıştır: <code>py -m agro_engine worker --field {a.season.fieldId}</code>
        </p>
      </Card>
    )
  }
  const failed = Object.entries(a.lastRun.steps).filter(([, v]) => v !== 'ok' && v !== 'atlandı')
  return (
    <p className="muted small">
      Son analiz: {a.lastRun.finishedAt ? new Date(a.lastRun.finishedAt).toLocaleString('tr-TR') : '—'}
      {' '}({STEP_STATUS_LABELS[a.lastRun.status] ?? a.lastRun.status})
      {failed.length > 0 && ` · tamamlanamayan: ${failed.map(([k]) => k).join(', ')}`}
    </p>
  )
}

function RecommendationCard({ rec }: { rec: NonNullable<SeasonAnalysis['recommendation']> }) {
  const t = recommendationText(rec)
  return (
    <div className={`callout callout-${t.tone}`}>
      <strong>{t.title}</strong>
      <div className="small">{t.detail} <span className="muted">({formatDate(rec.issuedOn)} önerisi)</span></div>
    </div>
  )
}

function SummaryCards({ a, normalYield, actualYield }:
  { a: SeasonAnalysis; normalYield: number | null; actualYield: number | null }) {
  const s = a.summary
  const stressDays = seasonTotals(a.waterBalance, s?.senescence ?? null).stressDays
  const estimate = s?.yieldRatio != null && normalYield != null ? s.yieldRatio * normalYield : null
  return (
    <div className="stats">
      <Stat label="Yeşerme" value={formatDate(s?.greenUp)} />
      <Stat label="Zirve" value={formatDate(s?.peak)} />
      <Stat label="Sararma" value={formatDate(s?.senescence)} />
      <Stat label="Yeşil kalma" value={s?.greenDays != null ? `${formatNumber(s.greenDays)} gün` : '—'} />
      <Stat label="Su stresli gün" value={a.waterBalance.length ? String(stressDays) : '—'} />
      <Stat label="Sudan tahmini verim"
            value={estimate != null ? `${formatNumber(estimate)} kg/da`
              : s?.yieldRatio != null ? `normalin %${formatNumber(s.yieldRatio * 100)}'i` : '—'}
            hint={actualYield != null ? `gerçek: ${formatNumber(actualYield)} kg/da` : undefined} />
    </div>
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

function ModelVsField({ a, events }: { a: SeasonAnalysis; events: { id: number; day: string; kind: keyof typeof EVENT_LABELS; detail: string | null }[] }) {
  type Row = { day: string; model?: string; field?: string }
  const rows: Row[] = [
    ...a.detections.map((d) => ({
      day: d.dayTo,
      model: `${DETECTION_LABELS[d.subtype] ?? d.subtype}${d.kind === 'ndvi_drop' && d.magnitude != null
        ? ` (NDVI −${d.magnitude.toFixed(2)})` : ''}${d.patchy ? ', lekeli' : ''}`,
    })),
    ...events.map((e) => ({ day: e.day, field: `${EVENT_LABELS[e.kind]}${e.detail ? `: ${e.detail}` : ''}` })),
  ].sort((x, y) => x.day.localeCompare(y.day))
  if (rows.length === 0) return <p className="muted">Bu sezonda ne model bir şey buldu ne de saha olayı girildi.</p>
  return (
    <table>
      <thead>
        <tr><th>Tarih</th><th>Model</th><th>Saha (senin kaydın)</th></tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            <td>{formatDate(r.day)}</td>
            <td>{r.model ?? ''}</td>
            <td>{r.field ?? ''}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
