// Types of the agro-web REST API (an exact counterpart of the Java records).

export type ISODate = string // "2026-06-27"
export type ISOInstant = string

export interface GeoJsonGeometry {
  type: 'Polygon' | 'MultiPolygon' | 'Point'
  coordinates: unknown[]
}

export type SoilTexture =
  | 'kum' | 'tinli_kum' | 'kumlu_tin' | 'tin' | 'siltli_tin'
  | 'silt' | 'siltli_killi_tin' | 'siltli_kil' | 'kil'
export type IrrigationMethod = 'damla' | 'yagmurlama' | 'salma' | 'yok'
export type Crop = 'aycicegi' | 'misir' | 'sogan' | 'bugday' | 'arpa' | 'kanola'
export type FieldEventKind =
  | 'dolu' | 'don' | 'sel' | 'kuraklik' | 'hastalik' | 'zararli'
  | 'ilaclama' | 'gubreleme' | 'ekim' | 'hasat' | 'surum' | 'diger'

export interface User {
  id: number
  email: string
  fullName: string
  phone: string | null
  createdAt: ISOInstant
}

export interface Field {
  id: number
  name: string
  geometry: GeoJsonGeometry
  centroid: GeoJsonGeometry | null
  areaM2: number
  areaDonum: number
  soilTexture: SoilTexture | null
  irrigationMethod: IrrigationMethod | null
  createdAt: ISOInstant
  archivedAt: ISOInstant | null
}

export interface FieldInput {
  name: string
  geometry: GeoJsonGeometry
  soilTexture: SoilTexture | null
  irrigationMethod: IrrigationMethod | null
}

export interface Season {
  id: number
  fieldId: number
  crop: Crop
  plantingDate: ISODate
  expectedEnd: ISODate | null
  harvestDate: ISODate | null
  stageDays: number[] | null
  normalYieldKgDa: number | null
  actualYieldKgDa: number | null
  notes: string | null
  open: boolean
  createdAt: ISOInstant
}

export interface SeasonInput {
  plantingDate: ISODate
  expectedEnd: ISODate | null
  harvestDate: ISODate | null
  stageDays: number[] | null
  normalYieldKgDa: number | null
  actualYieldKgDa: number | null
  notes: string | null
}

export interface Irrigation {
  id: number
  seasonId: number
  day: ISODate
  grossMm: number
  method: IrrigationMethod | null
  note: string | null
}

export interface IrrigationInput {
  day: ISODate
  grossMm: number
  method: IrrigationMethod | null
  note: string | null
}

export interface FieldEvent {
  id: number
  fieldId: number
  seasonId: number | null
  kind: FieldEventKind
  day: ISODate
  dayEnd: ISODate | null
  detail: string | null
  product: string | null
  severity: number | null
  note: string | null
  createdAt: ISOInstant
}

export interface FieldEventInput {
  kind: FieldEventKind
  day: ISODate
  dayEnd: ISODate | null
  seasonId: number | null
  detail: string | null
  product: string | null
  severity: number | null
  note: string | null
}

// ------------------------------------------------------------------ season analysis (worker results)

export interface SeasonAnalysis {
  season: Season
  fieldName: string
  window: { from: ISODate; to: ISODate }
  summary: {
    greenUp: ISODate | null
    peak: ISODate | null
    senescence: ISODate | null
    greenDays: number | null
    senescenceEarlyFrac: number | null
    floweringFrom: ISODate | null
    floweringTo: ISODate | null
    yieldRatio: number | null
    updatedAt: ISOInstant
  } | null
  recommendation: {
    issuedOn: ISODate
    action: 'sula' | 'bekle' | 'sezon_disi' | 'kesildi'
    reason: string
    targetDay: ISODate | null
    netMm: number | null
    grossMm: number | null
    drMm: number
    rawMm: number
    tawMm: number
    expectedRainMm: number | null
  } | null
  optical: OpticalPoint[]
  radar: { day: ISODate; orbit: string; vvDb: number; vhVvDb: number; vvAnomalyDb: number | null }[]
  waterBalance: WaterBalanceDay[]
  weather: WeatherDay[]
  forecast: { issuedOn: ISODate; days: WeatherDay[] } | null
  detections: Detection[]
  assessments: Assessment[]
  disease: { disease: string; days: { day: ISODate; level: 'orta' | 'yuksek' }[] }[]
  images: AnalysisImage[]
  lastRun: { finishedAt: ISOInstant | null; status: string; steps: Record<string, string> } | null
}

export interface OpticalPoint {
  day: ISODate
  validFrac: number
  ndvi: number | null
  ndviP10: number | null
  ndviP90: number | null
  ndre: number | null
  ndmi: number | null
  hazy: boolean
  note: string | null
  /** ESA biophysical model; null for old days whose extra bands were not downloaded. */
  lai: number | null        // leaf area, m²/m²
  laiP10: number | null
  laiP90: number | null
  ccc: number | null        // kanopi klorofili, µg/cm² zemin
  cwc: number | null        // kanopi suyu, g/cm² zemin
  fcover: number | null
  cab: number | null        // yaprak klorofili, µg/cm² yaprak
  cw: number | null         // yaprak suyu, g/cm² yaprak
  bioLowConfidence: boolean | null
  anglesApprox: boolean | null
}

export interface Assessment {
  day: ISODate
  canopy: 'normal' | 'sararma' | 'yaprak_kaybi' | null
  water: 'normal' | 'su_stresi' | 'kontrol' | 'model_kuru' | null
  confidence: 'yuksek' | 'orta' | 'dusuk' | null
  skipped: string | null
  details: Record<string, unknown>
}

export interface WaterBalanceDay {
  day: ISODate
  dap: number
  kc: number
  kcSource: 'tablo' | 'uydu'
  zrM: number
  et0Mm: number
  etcMm: number
  etcAdjMm: number
  pEffMm: number
  irrigationMm: number
  dpMm: number
  drMm: number
  rawMm: number
  tawMm: number
  ks: number
  /** FAO-56 dual coefficient: kc = kcb (transpiration) + ke (evaporation from the soil). null in old records. */
  kcb: number | null
  ke: number | null
  evapMm: number | null
  inSeason: boolean | null
}

export interface Detection {
  kind: 'ndvi_drop' | 'wet'
  subtype: string
  dayFrom: ISODate
  dayTo: ISODate
  magnitude: number | null
  patchy: boolean | null
}

export interface AnalysisImage {
  id: number
  day: ISODate | null
  kind: 'ndvi_map' | 'ndre_map' | 'ndmi_map' | 'lai_map' | 'cab_map' | 'phenology_map' | string
  url: string
  bounds: [[number, number], [number, number]] | null
}

export interface WeatherDay {
  day: ISODate
  tminC: number | null
  tmaxC: number | null
  precipMm: number
  et0Mm: number
}
