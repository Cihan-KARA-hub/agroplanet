// Turkish equivalents of the codes (server codes do not change, only the display).
import type { Crop, FieldEventKind, IrrigationMethod, SoilTexture } from './api/types'

export const SOIL_LABELS: Record<SoilTexture, string> = {
  kum: 'Kum',
  tinli_kum: 'Tınlı kum',
  kumlu_tin: 'Kumlu tın',
  tin: 'Tın',
  siltli_tin: 'Siltli tın',
  silt: 'Silt',
  siltli_killi_tin: 'Siltli killi tın',
  siltli_kil: 'Siltli kil',
  kil: 'Kil',
}

export const IRRIGATION_LABELS: Record<IrrigationMethod, string> = {
  damla: 'Damla',
  yagmurlama: 'Yağmurlama',
  salma: 'Salma',
  yok: 'Sulanmıyor',
}

export const CROP_LABELS: Record<Crop, string> = {
  aycicegi: 'Ayçiçeği',
  misir: 'Mısır',
  sogan: 'Soğan',
  bugday: 'Buğday',
  arpa: 'Arpa',
  kanola: 'Kanola',
}

export const EVENT_LABELS: Record<FieldEventKind, string> = {
  dolu: 'Dolu',
  don: 'Don',
  sel: 'Sel',
  kuraklik: 'Kuraklık',
  hastalik: 'Hastalık',
  zararli: 'Zararlı',
  ilaclama: 'İlaçlama',
  gubreleme: 'Gübreleme',
  ekim: 'Ekim',
  hasat: 'Hasat',
  surum: 'Sürüm',
  diger: 'Diğer',
}

/** A [code, label] list for select boxes. */
export function options<K extends string>(labels: Record<K, string>): [K, string][] {
  return Object.entries(labels) as [K, string][]
}

const DATE = new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })

/** "2026-06-27" -> "27 Haziran 2026" (saat dilimi kaymadan). */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const [y, m, d] = iso.split('-').map(Number)
  return DATE.format(new Date(y, m - 1, d))
}

export function formatNumber(n: number | null | undefined, digits = 0): string {
  if (n == null) return '—'
  // so that -0.3 does not become "-0" when rounded
  const f = 10 ** digits
  if (Math.round(n * f) === 0) n = 0
  return n.toLocaleString('tr-TR', { maximumFractionDigits: digits, minimumFractionDigits: digits })
}

/** The model's detection types (the worker's DropKind and radar classes). */
export const DETECTION_LABELS: Record<string, string> = {
  ani: 'Ani düşüş (dolu, sel, don ya da hastalık olabilir)',
  olgunlasma_hizlanan: 'Olgunlaşmada hızlanan düşüş',
  olgunlasma: 'Olgunlaşma / kuruma',
  olgunlasma_baslangici: 'Olgunlaşmanın başlangıcı',
  hasat: 'Hasat ya da biçim',
  gecici: 'Geçici (bulut / pus kalıntısı)',
  yagmur: 'Islanma: yağmur',
  sulama: 'Islanma: kayıtlı sulama',
  sulama_adayi: 'Islanma: yağmur yok, kayıtsız sulama olabilir',
  islanma: 'Islanma (hava verisi henüz yok, sebep bilinmiyor)',
}

export const DISEASE_LABELS: Record<string, string> = {
  sari_pas: 'Sarı pas',
  kahverengi_pas: 'Kahverengi pas',
  septoria: 'Septorya yaprak lekesi',
  yaprak_lekesi: 'Arpa yaprak lekeleri',
  basak_yanikligi: 'Başak yanıklığı (Fusarium)',
}

export const STEP_STATUS_LABELS: Record<string, string> = {
  ok: 'tamam',
  partial: 'kısmen',
  failed: 'başarısız',
  running: 'sürüyor',
}

/** "2026-06-27" -> "27 Haz" (short, for chart axes). */
export function formatShortDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' })
}

/** ISO day -> timestamp (common time axis in charts). */
export function dayToTime(iso: string): number {
  const [y, m, d] = iso.split('-').map(Number)
  return Date.UTC(y, m - 1, d)
}

export function timeToDay(t: number): string {
  return new Date(t).toISOString().slice(0, 10)
}

/** Crop and water assessment (agro_engine/analysis/assessment.py). */
export const CANOPY_LABELS: Record<string, string> = {
  normal: 'Yapraklar normal',
  sararma: 'Yapraklar sararıyor',
  yaprak_kaybi: 'Yaprak azalıyor',
}

export const WATER_ASSESSMENT_LABELS: Record<string, string> = {
  normal: 'Su sorunu yok',
  su_stresi: 'Su stresi',
  kontrol: 'Tarlaya bak',
  model_kuru: 'Su dengesi fazla kuru hesaplıyor olabilir',
}

export const CONFIDENCE_LABELS: Record<string, string> = {
  yuksek: 'yüksek güven',
  orta: 'orta güven',
  dusuk: 'düşük güven',
}

export const SKIP_LABELS: Record<string, string> = {
  sezon_disi: 'sezon dışı',
  sararma_sonrasi: 'sararma sonrası: olgunlaşmada su kaybı doğaldır',
  ciceklenme: 'kanola çiçeklenmesi: sarı çiçekler yansımayı değiştirir',
  puskul: 'mısır püskül dönemi: püsküller yansımayı değiştirir',
  tabla: 'ayçiçeği tabla dönemi: tablalar yansımayı değiştirir',
  biyofizik_yok: 'yaprak alanı ölçümü yok (ek bantlar indirilmemiş)',
  az_yaprak: 'bitki henüz küçük: yaprak başına değerler güvenilmez',
}
