import type { Crop, WaterBalanceDay } from '../../api/types'
import { CROP_LABELS, formatDate, formatNumber } from '../../labels'
import { SoilWaterChart } from './SoilWaterChart'
import { WATER_STATE_LABELS, cropDayOn, isDryDown, seasonTotals, split, waterLevel } from './logic/water'

interface Props {
  days: WaterBalanceDay[]
  crop: Crop
  /** Yellowing date from the satellite: the water deficit after it is drying out before harvest and does not count as stress. */
  senescence: string | null
  window: { from: string; to: string }
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

/**
 * The FAO-56 water balance explained in the farmer's language: the soil is a water store; weather and the plant draw
 * water from it every day, rain and irrigation fill it.
 */
export function WaterStatus({ days, crop, senescence, window, selectedDay, onSelectDay }: Props) {
  const d = cropDayOn(days, selectedDay)
  if (!d) return <p className="muted">Su dengesi hesaplanmadı (hava verisi yok).</p>
  const totals = seasonTotals(days, senescence)
  const dryDown = isDryDown(d.day, senescence)
  const cropName = CROP_LABELS[crop]

  return (
    <div className="water">
      <div className="water-top">
        <Tank d={d} dryDown={dryDown} />
        <div>
          {selectedDay && selectedDay !== d.day && (
            <p className="muted small">
              {formatDate(selectedDay)} sezon dışında (bitki su çekmiyor); sezonun en yakın günü gösteriliyor.
            </p>
          )}
          <DayFlow d={d} cropName={cropName} dryDown={dryDown} />
        </div>
      </div>

      <SoilWaterChart days={days} window={window} selectedDay={selectedDay} onSelectDay={onSelectDay} />

      <div className="stats">
        <Stat label="Toprağa giren yağış" value={`${formatNumber(totals.rainMm)} mm`} />
        <Stat label="Sulama" value={totals.irrigationMm > 0 ? `${formatNumber(totals.irrigationMm)} mm` : 'yok'} />
        <Stat label="Tarladan giden su" value={`${formatNumber(totals.cropUseMm)} mm`}
              hint={totals.evaporationMm > 0
                ? `${CROP_LABELS[crop].toLocaleLowerCase('tr-TR')} terledi ${formatNumber(totals.transpirationMm)} mm, topraktan buharlaştı ${formatNumber(totals.evaporationMm)} mm`
                : undefined} />
        <Stat label="Su ihtiyacı karşılandı mı" value={totals.cropDemandMm - totals.cropUseMm >= 1
                ? `%${formatNumber(100 * totals.cropUseMm / totals.cropDemandMm)}` : 'tamamı'}
              hint={totals.cropDemandMm - totals.cropUseMm >= 1
                ? `susuzluktan ${formatNumber(totals.cropDemandMm - totals.cropUseMm)} mm eksik terledi` : undefined} />
        <Stat label="Su stresli gün" value={String(totals.stressDays)}
              hint={totals.dryDownDays > 0
                ? `sararmadan sonraki ${totals.dryDownDays} gün sayılmadı (hasat öncesi kuruma)`
                : senescence ? 'bitki yeşilken' : undefined} />
        <Stat label="Derine kaçan su" value={`${formatNumber(totals.deepLossMm)} mm`}
              hint="kökün altına sızdı, bitki kullanamadı" />
        {totals.driest && (
          <Stat label="Deponun en boş günü" value={formatDate(totals.driest.day)}
                hint={`%${formatNumber(totals.driest.pct)} doluydu`} />
        )}
      </div>

      <details className="explain">
        <summary>Bu hesap nasıl yapılıyor? (FAO-56, çift katsayılı yöntem)</summary>
        <ol>
          <li>
            <strong>Havanın su talebi (ET₀):</strong> Sıcaklık, rüzgâr, nem ve güneşe göre havanın o gün
            topraktan ve bitkiden ne kadar su "emdiği". Dünya Gıda ve Tarım Örgütü'nün (FAO) 56 numaralı
            yöntemiyle, tarlanın kendi hava verisinden hesaplanır.
          </li>
          <li>
            <strong>Bitkinin terlemesi (Kcb):</strong> {CROP_LABELS[crop]} bu talebin ne kadarını yapraklarından
            terleyerek kullanır? Çıkışta az, başaklanmada en çok, olgunlukta yine az. Kcb'yi tablodan değil,
            uydunun ölçtüğü yeşillikten alıyoruz; yani tarlanın gerçek gelişimine göre. Bölgenin rüzgârı ve
            nemi de hesaba katılır: kuru ve rüzgârlı havada bitki daha çok su harcar.
          </li>
          <li>
            <strong>Topraktan buharlaşma (Ke):</strong> Yağmur ya da sulamadan sonra ıslak toprak yüzeyi de su
            kaybeder. İlk günler hızlı, yüzey kurudukça yavaş. Bitki yeşerip toprağı gölgeledikçe azalır;
            damla sulamada yalnızca damlatıcı çevresi ıslandığı için küçüktür.
          </li>
          <li>
            <strong>Tarladan giden su = terleme + buharlaşma.</strong> Bu kadar su her gün depodan eksilir.
            Toprak çok kuruyunca bitki terlemesini kısar (su stresi).
          </li>
          <li>
            <strong>Depo:</strong> Kökün ulaştığı derinlikteki toprağın tutabildiği kullanılabilir su. Kök
            derinleştikçe depo büyür; toprak türü (kumlu az, killi çok tutar) depo boyunu belirler. Bitki
            deponun yaklaşık yarısını zorlanmadan çeker; daha aşağısında stres başlar ve tüketimini kısar.
          </li>
          <li>
            <strong>Yağış ve sulama</strong> depoyu doldurur. Depo taşarsa fazlası köklerin altına sızar
            ("derine kaçan su").
          </li>
        </ol>
      </details>
    </div>
  )
}

/** Soil water store: fullness, the stress limit and how far it is from the limit. */
function Tank({ d, dryDown }: { d: WaterBalanceDay; dryDown: boolean }) {
  const l = waterLevel(d)
  return (
    <div className="tank-wrap">
      <div className="muted small">{formatDate(d.day)} · toprak su deposu</div>
      <div className="tank" aria-label={`Depo yüzde ${Math.round(l.availablePct)} dolu`}>
        <div className={`tank-fill tank-${l.state}`} style={{ height: `${Math.min(100, l.availablePct)}%` }} />
        <div className="tank-line" style={{ bottom: `${l.stressPct}%` }}><span>stres sınırı</span></div>
      </div>
      <div className="tank-pct">%{formatNumber(l.availablePct)} dolu</div>
      {dryDown && l.state !== 'rahat'
        ? <div className="pill pill-azaliyor">Hasat öncesi kuruma</div>
        : <div className={`pill pill-${l.state}`}>{l.atLimit ? 'Stres sınırında' : WATER_STATE_LABELS[l.state]}</div>}
    </div>
  )
}

/** That day's water calculation, step by step with its numbers. */
function DayFlow({ d, cropName, dryDown }: { d: WaterBalanceDay; cropName: string; dryDown: boolean }) {
  const l = waterLevel(d)
  const sp = split(d)
  const n = (v: number, digits = 1) => formatNumber(v, digits)
  return (
    <div className="flow">
      <div className="flow-steps">
        <FlowBox label="Havanın su talebi" value={`${n(d.et0Mm)} mm`} note="ET₀" />
        <span className="flow-op">→</span>
        {d.kcb != null && d.ke != null ? (
          <>
            <FlowBox label={`${cropName} terlemesi`} value={`${n(sp.transpiration)} mm`}
                     note={`Kcb ${n(d.kcb, 2)} (${d.kcSource === 'uydu' ? 'uydudan' : 'tablodan'})${d.ks < 1 ? `, susuzluktan ×${n(d.ks, 2)}` : ''}`} />
            <span className="flow-op">+</span>
            <FlowBox label="Topraktan buharlaşma" value={`${n(sp.evaporation)} mm`}
                     note={`Ke ${n(d.ke, 2)} · ${d.ke > 0.3 ? 'yüzey ıslak' : d.ke > 0.05 ? 'yüzey kuruyor' : 'yüzey kuru ya da gölgede'}`} />
            <span className="flow-op">=</span>
          </>
        ) : (
          <>
            <FlowBox label={`${cropName} katsayısı (Kc)`} value={n(d.kc, 2)} note={d.kcSource === 'uydu' ? 'uydudan' : 'tablodan'} />
            <span className="flow-op">=</span>
          </>
        )}
        <FlowBox label="Tarladan giden su" value={`${n(d.etcAdjMm)} mm`}
                 note={d.ks < 1 ? `susuzluktan kısıldı (${n(d.etcMm)} mm isterdi)` : 'tam karşılandı'} tone="out" />
        {(d.pEffMm > 0 || d.irrigationMm > 0) && <span className="flow-op">+</span>}
        {d.pEffMm > 0 && <FlowBox label="Toprağa giren yağış" value={`${n(d.pEffMm)} mm`} tone="in" />}
        {d.irrigationMm > 0 && <FlowBox label="Sulama" value={`${n(d.irrigationMm)} mm`} tone="in" />}
      </div>
      <p>
        Kökler yaklaşık <strong>{n(d.zrM)} m</strong> derinde. Bu derinlikte toprak en fazla{' '}
        <strong>{n(d.tawMm, 0)} mm</strong> kullanılabilir su tutar; şu an <strong>{n(l.availableMm, 0)} mm</strong> var.{' '}
        {dryDown && l.state !== 'rahat'
          ? <>Bitki sararıyor, tane dolumu bitti: bu dönemde topraktaki suyun azalması normaldir, verimi
            etkilemez ve sulama gerekmez.</>
          : l.state === 'stres'
          ? <>Bitki stres sınırının altında: tüketimini kısıyor, verim kaybı başladı.</>
          : l.atLimit
          ? <>Depo stres sınırına indi: yağmur ya da sulama olmazsa bitki ertesi günden itibaren zorlanır.</>
          : <>Stres başlamadan bitkinin çekebileceği <strong>{n(l.untilStressMm, 0)} mm</strong> daha su var
            {d.etcMm > 0 && <> (bugünkü tüketimle ~{Math.floor(l.untilStressMm / d.etcMm)} gün)</>}.</>}
      </p>
    </div>
  )
}

function FlowBox({ label, value, note, tone }: { label: string; value: string; note?: string; tone?: 'in' | 'out' }) {
  return (
    <div className={`flow-box${tone ? ` flow-${tone}` : ''}`}>
      <div className="small muted">{label}</div>
      <div className="flow-value">{value}</div>
      {note && <div className="small muted">{note}</div>}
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
