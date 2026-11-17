import { useMemo, useState } from 'react'
import { ImageOverlay } from 'react-leaflet'
import type { AnalysisImage, Field } from '../../api/types'
import { BaseMap } from '../../components/BaseMap'
import { FieldsLayer } from '../../components/FieldsLayer'
import { useBlobUrl } from '../../hooks/useBlobUrl'
import { formatDate } from '../../labels'

type Layer = 'ndvi_map' | 'ndre_map' | 'ndmi_map' | 'phenology_map'

/** Lejantlar worker'daki renk ölçekleriyle aynı (agro_engine/report/overlay.py). */
const LAYERS: Record<Layer, { label: string; gradient: string; min: string; max: string }> = {
  ndvi_map: { label: 'NDVI (yeşillik)', gradient: 'linear-gradient(90deg,#a50026,#fdae61,#ffffbf,#a6d96a,#006837)', min: '0', max: '1' },
  ndre_map: { label: 'NDRE (klorofil)', gradient: 'linear-gradient(90deg,#a50026,#fdae61,#ffffbf,#a6d96a,#006837)', min: '0', max: '0,8' },
  ndmi_map: { label: 'NDMI (su)', gradient: 'linear-gradient(90deg,#8c510a,#dfc27d,#f5f5f5,#80cdc1,#01665e)', min: '−0,3', max: '0,6' },
  phenology_map: { label: 'Sararma tarihi', gradient: 'linear-gradient(90deg,#b2182b,#f4a582,#f7f7f7,#92c5de,#2166ac)', min: '15 gün erken', max: '15 gün geç' },
}

interface Props {
  field: Pick<Field, 'id' | 'name' | 'geometry'>
  images: AnalysisImage[]
  selectedDay: string | null
  onSelectDay: (day: string) => void
}

/** Uydu haritası: seçilen günün indeksi tarlanın üstüne konur. */
export function SceneMap({ field, images, selectedDay, onSelectDay }: Props) {
  const [layer, setLayer] = useState<Layer>('ndvi_map')
  const dated = useMemo(() => images.filter((i) => i.kind === layer && i.day), [images, layer])
  const days = dated.map((i) => i.day as string)
  const day = layer === 'phenology_map' ? null : nearest(days, selectedDay)
  const image = layer === 'phenology_map'
    ? images.find((i) => i.kind === 'phenology_map') ?? null
    : dated.find((i) => i.day === day) ?? null
  const url = useBlobUrl(image?.url ?? null)
  const legend = LAYERS[layer]
  const available = (Object.keys(LAYERS) as Layer[]).filter((k) => images.some((i) => i.kind === k))

  return (
    <div>
      <div className="row map-toolbar">
        <div className="segmented">
          {available.map((k) => (
            <button key={k} className={k === layer ? '' : 'secondary'} onClick={() => setLayer(k)}>
              {LAYERS[k].label}
            </button>
          ))}
        </div>
        {layer !== 'phenology_map' && days.length > 0 && (
          <label className="inline">
            Tarih
            <select value={day ?? ''} onChange={(e) => onSelectDay(e.target.value)}>
              {days.map((d) => <option key={d} value={d}>{formatDate(d)}</option>)}
            </select>
          </label>
        )}
      </div>
      <BaseMap height={380} fitTo={[field.geometry]}>
        <FieldsLayer fields={[field as Field]} />
        {url && image?.bounds && <ImageOverlay key={url} url={url} bounds={image.bounds} opacity={0.95} />}
      </BaseMap>
      <div className="legend">
        <span>{legend.min}</span>
        <span className="legend-bar" style={{ background: legend.gradient }} />
        <span>{legend.max}</span>
      </div>
      {available.length === 0 && <p className="muted small">Bu sezon için uydu haritası yok.</p>}
    </div>
  )
}

/** Seçilen güne en yakın görüntü günü (seçim yoksa en son). */
function nearest(days: string[], target: string | null): string | null {
  if (days.length === 0) return null
  if (!target) return days[days.length - 1]
  return days.reduce((best, d) =>
    Math.abs(Date.parse(d) - Date.parse(target)) < Math.abs(Date.parse(best) - Date.parse(target)) ? d : best)
}
