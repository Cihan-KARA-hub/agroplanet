// Grafiklerin ortak renkleri ve eksen biçimleri.
import { formatShortDate, timeToDay } from '../../labels'

export const COLORS = {
  ndvi: '#2f8f46',
  ndre: '#7a4bc2',
  ndmi: '#2a7fb8',
  band: '#2f8f46',
  depletion: '#c0602b',
  raw: '#8a8a8a',
  rain: '#5aa0d8',
  irrigation: '#2a5fb8',
  event: '#b3261e',
  detection: '#d48a00',
  grid: 'rgba(127,127,127,0.2)',
  soil: '#2a7fb8',
  stress: '#c0392b',
  temp: '#e07b39',
  frost: '#5aa0d8',
  selected: '#1f2a1c',
}

export const timeAxis = {
  dataKey: 't',
  type: 'number' as const,
  scale: 'time' as const,
  domain: ['dataMin', 'dataMax'] as [string, string],
  tickFormatter: (t: number) => formatShortDate(timeToDay(t)),
  minTickGap: 28,
}
