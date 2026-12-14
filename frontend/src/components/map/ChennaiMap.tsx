import type { ReactNode } from 'react'
import L, { type LatLngExpression } from 'leaflet'
import { MapContainer, TileLayer, ZoomControl } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png'
import markerIcon from 'leaflet/dist/images/marker-icon.png'
import markerShadow from 'leaflet/dist/images/marker-shadow.png'
import { cn } from '@/lib/utils'

// Vite doesn't resolve Leaflet's default icon URLs - wire them explicitly.
delete (L.Icon.Default.prototype as unknown as { _getIconUrl?: unknown })._getIconUrl
L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
})

export const CHENNAI_CENTER: [number, number] = [13.0827, 80.2707]

interface ChennaiMapProps {
  center?: LatLngExpression
  zoom?: number
  className?: string
  scrollWheelZoom?: boolean
  /** Overlays: Marker, Polygon, GeoJSON, Circle, etc. from react-leaflet. */
  children?: ReactNode
}

export function ChennaiMap({
  center = CHENNAI_CENTER,
  zoom = 11,
  className,
  scrollWheelZoom = true,
  children,
}: ChennaiMapProps) {
  return (
    <div className={cn('relative h-[420px] w-full overflow-hidden rounded-xl border border-slate-200', className)}>
      <MapContainer
        center={center}
        zoom={zoom}
        scrollWheelZoom={scrollWheelZoom}
        zoomControl={false}
        className="h-full w-full"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <ZoomControl position="bottomright" />
        {children}
      </MapContainer>
    </div>
  )
}
