import type { MapLayer } from './logic/scenes'

/** The legends are the same as the colour scales in the worker (agro_engine/report/overlay.py). */
export const LAYERS: Record<MapLayer, { label: string; hint: string; gradient: string; min: string; max: string }> = {
  ndvi_map: { label: 'Yeşillik', hint: 'NDVI: bitki örtüsünün yoğunluğu',
              gradient: 'linear-gradient(90deg,#a50026,#fdae61,#ffffbf,#a6d96a,#006837)', min: 'toprak', max: 'yoğun yeşil' },
  ndre_map: { label: 'Klorofil', hint: 'NDRE: yaprağın canlılığı; zirvede bile tarla içi farkları gösterir',
              gradient: 'linear-gradient(90deg,#a50026,#fdae61,#ffffbf,#a6d96a,#006837)', min: 'zayıf', max: 'güçlü' },
  ndmi_map: { label: 'Bitkideki su', hint: 'NDMI: yaprak ve gövdedeki su',
              gradient: 'linear-gradient(90deg,#8c510a,#dfc27d,#f5f5f5,#80cdc1,#01665e)', min: 'kuru', max: 'nemli' },
  lai_map: { label: 'Yaprak alanı', hint: 'ESA biyofiziksel modeli: m² toprak başına m² yaprak',
             gradient: 'linear-gradient(90deg,#ffffe5,#d9f0a3,#78c679,#238443,#004529)', min: '0', max: '6 m²/m²' },
  cab_map: { label: 'Yaprak klorofili', hint: 'ESA biyofiziksel modeli: yaprak başına klorofil (sararma). Yaprak alanı 1\'in altındaki yerlerde boş',
             gradient: 'linear-gradient(90deg,#a50026,#fdae61,#ffffbf,#a6d96a,#006837)', min: '15 µg/cm²', max: '65 µg/cm²' },
}

export const PHENOLOGY_LEGEND = {
  gradient: 'linear-gradient(90deg,#b2182b,#f4a582,#f7f7f7,#92c5de,#2166ac)', min: '15 gün erken sarardı', max: '15 gün geç',
}
