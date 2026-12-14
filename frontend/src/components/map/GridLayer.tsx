import { memo, useMemo } from 'react'
import { Rectangle } from 'react-leaflet'
import type { LatLngBoundsLiteral } from 'leaflet'

export const GRID_BBOX = { minLon: 80.0, maxLon: 80.4, minLat: 12.8, maxLat: 13.3 }
export const GRID_STEP = 0.01

const BRAND_PURPLE = '#782B90'
const BRAND_YELLOW = '#FFF200'

export interface GridCell {
  key: string
  /** [[south, west], [north, east]] */
  bounds: LatLngBoundsLiteral
  /** [west, south, east, north] */
  box: [number, number, number, number]
}

const round = (n: number) => Math.round(n * 1e4) / 1e4

export function buildGridCells(): GridCell[] {
  const cols = Math.round((GRID_BBOX.maxLon - GRID_BBOX.minLon) / GRID_STEP)
  const rows = Math.round((GRID_BBOX.maxLat - GRID_BBOX.minLat) / GRID_STEP)
  const cells: GridCell[] = []
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const w = round(GRID_BBOX.minLon + c * GRID_STEP)
      const e = round(w + GRID_STEP)
      const s = round(GRID_BBOX.minLat + r * GRID_STEP)
      const n = round(s + GRID_STEP)
      cells.push({
        key: `${r}:${c}`,
        bounds: [
          [s, w],
          [n, e],
        ],
        box: [w, s, e, n],
      })
    }
  }
  return cells
}

/** Closed GeoJSON ring ([lon, lat]) for a cell. */
export function cellPolygon([w, s, e, n]: GridCell['box']) {
  return {
    type: 'Polygon' as const,
    coordinates: [
      [
        [w, s],
        [e, s],
        [e, n],
        [w, n],
        [w, s],
      ],
    ],
  }
}

const OFF = { color: BRAND_PURPLE, weight: 0.5, opacity: 0.35, fillColor: BRAND_PURPLE, fillOpacity: 0.02 }
const ON = { color: BRAND_PURPLE, weight: 1.5, opacity: 1, fillColor: BRAND_YELLOW, fillOpacity: 0.6 }

const Cell = memo(function Cell({ cell, active, onToggle }: { cell: GridCell; active: boolean; onToggle: (k: string) => void }) {
  return (
    <Rectangle
      bounds={cell.bounds}
      pathOptions={active ? ON : OFF}
      eventHandlers={{ click: () => onToggle(cell.key) }}
    />
  )
})

export function GridLayer({
  selectedKeys,
  onToggle,
  cells: cellsProp,
}: {
  selectedKeys: Set<string>
  onToggle: (key: string) => void
  cells?: GridCell[]
}) {
  const built = useMemo(() => cellsProp ?? buildGridCells(), [cellsProp])
  return (
    <>
      {built.map((c) => (
        <Cell key={c.key} cell={c} active={selectedKeys.has(c.key)} onToggle={onToggle} />
      ))}
    </>
  )
}
