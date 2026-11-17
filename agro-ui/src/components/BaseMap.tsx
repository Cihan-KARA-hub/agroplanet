import { useEffect, type ReactNode } from 'react'
import { LayersControl, MapContainer, TileLayer, useMap } from 'react-leaflet'
import L from 'leaflet'
import type { GeoJsonGeometry } from '../api/types'
import { toFeature } from '../geo'
import 'leaflet/dist/leaflet.css'

/** Tarlaların bulunduğu bölge (Amasya); başka veri yoksa harita buradan açılır. */
const DEFAULT_CENTER: [number, number] = [40.76, 35.48]

interface Props {
  children?: ReactNode
  height?: number | string
  /** Bu geometrilerin hepsi görünecek şekilde yakınlaştır. */
  fitTo?: GeoJsonGeometry[]
}

/** Uydu ve sokak haritası arasında geçiş yapılabilen temel harita. */
export function BaseMap({ children, height = 420, fitTo }: Props) {
  return (
    <MapContainer center={DEFAULT_CENTER} zoom={13} style={{ height, width: '100%' }} scrollWheelZoom>
      <LayersControl position="topright">
        <LayersControl.BaseLayer checked name="Uydu">
          <TileLayer
            url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
            attribution="Görüntü © Esri, Maxar, Earthstar Geographics"
            maxZoom={19}
          />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Harita">
          <TileLayer
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            attribution="© OpenStreetMap katkıcıları"
            maxZoom={19}
          />
        </LayersControl.BaseLayer>
      </LayersControl>
      {fitTo && fitTo.length > 0 && <FitBounds geometries={fitTo} />}
      {children}
    </MapContainer>
  )
}

function FitBounds({ geometries }: { geometries: GeoJsonGeometry[] }) {
  const map = useMap()
  const key = JSON.stringify(geometries.map((g) => g.coordinates).slice(0, 50))
  useEffect(() => {
    const bounds = L.geoJSON(geometries.map(toFeature)).getBounds()
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 17 })
    // geometriler içerik olarak değişince yeniden yakınlaştır
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, key])
  return null
}
