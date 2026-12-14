import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import L, { type LatLngTuple } from 'leaflet'
import type { GeoJsonObject } from 'geojson'
import { Circle, GeoJSON, Marker, Popup } from 'react-leaflet'
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ClipboardPlus,
  Grid3x3,
  Lightbulb,
  MapPin,
  Play,
  Save,
  Search,
  ShieldAlert,
  Store as StoreIcon,
  Target,
  X,
} from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { AssignScoutingModal } from '@/components/AssignScoutingModal'
import { ChennaiMap } from '@/components/map/ChennaiMap'
import { GridLayer, buildGridCells, cellPolygon } from '@/components/map/GridLayer'
import { MapViewController, type MapViewTarget } from '@/components/map/MapViewController'
import { Badge, Button, Card, CardContent, CardHeader, EmptyState, Input, Spinner, StatusBadge } from '@/components/ui'
import { api, getErrorMessage } from '@/services/api'
import { cn, humanize } from '@/lib/utils'
import type {
  AnalysisStatus,
  AnalysisStatusPayload,
  Area,
  AreaAnalysis,
  AreaHotspot,
  GeoJsonGeometry,
  LocationSearchResult,
  NearbyStore,
  Paginated,
  SavomartStore,
} from '@/types'

const BRAND_PURPLE = '#782B90'
const BRAND_YELLOW = '#FFF200'
const POLL_INTERVAL_MS = 2000
const POLL_TIMEOUT_MS = 5 * 60 * 1000

/** Backend sends [lon, lat]; Leaflet wants [lat, lon]. */
const toLatLng = (c: [number, number]): LatLngTuple => [c[1], c[0]]

const SUITABILITY_STYLE: Record<string, { fill: string; stroke: string; label: string }> = {
  HIGH: { fill: '#22c55e', stroke: '#15803d', label: 'High · 80–100' },
  MEDIUM: { fill: '#f97316', stroke: '#c2410c', label: 'Medium · 50–79' },
  LOW: { fill: '#ef4444', stroke: '#b91c1c', label: 'Low · below 50' },
}

function hotspotSuitability(h: AreaHotspot): 'HIGH' | 'MEDIUM' | 'LOW' {
  if (h.suitability === 'HIGH' || h.suitability === 'MEDIUM' || h.suitability === 'LOW') return h.suitability
  if (h.score != null) {
    if (h.score >= 80) return 'HIGH'
    if (h.score >= 50) return 'MEDIUM'
    return 'LOW'
  }
  if (h.priority === 1) return 'HIGH'
  if (h.priority === 2) return 'MEDIUM'
  return 'LOW'
}

const sectionIcon = (label: string, suitability: 'HIGH' | 'MEDIUM' | 'LOW') => {
  const colors = SUITABILITY_STYLE[suitability]
  const short = label.replace(/^Area\s+/i, '')
  return L.divIcon({
    className: '',
    html: `<div style="min-width:34px;height:28px;padding:0 6px;border-radius:8px;background:${colors.fill};border:2px solid ${colors.stroke};color:#fff;font-weight:800;font-size:11px;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(0,0,0,.35);white-space:nowrap">${short}</div>`,
    iconSize: [34, 28],
    iconAnchor: [17, 14],
  })
}

const storeIcon = L.divIcon({
  className: '',
  html: `<div style="width:22px;height:22px;border-radius:6px;background:${BRAND_PURPLE};border:2px solid ${BRAND_YELLOW};color:${BRAND_YELLOW};font-weight:800;font-size:12px;display:flex;align-items:center;justify-content:center;box-shadow:0 1px 4px rgba(0,0,0,.35)">S</div>`,
  iconSize: [22, 22],
  iconAnchor: [11, 11],
})

const approxIcon = L.divIcon({
  className: '',
  html: `<div style="width:26px;height:26px;border-radius:9999px;background:rgba(255,242,0,.35);border:2px dashed ${BRAND_PURPLE};display:flex;align-items:center;justify-content:center"><div style="width:8px;height:8px;border-radius:9999px;background:${BRAND_PURPLE}"></div></div>`,
  iconSize: [26, 26],
  iconAnchor: [13, 13],
})

function boundsOf(geometry: GeoJsonGeometry) {
  return L.geoJSON(geometry as unknown as GeoJsonObject).getBounds()
}

function scoreTone(score: number | null | undefined) {
  if (score == null) return { text: 'text-slate-500', bar: 'bg-slate-300', label: 'n/a' }
  if (score >= 80) return { text: 'text-emerald-600', bar: 'bg-emerald-500', label: 'High (80–100)' }
  if (score >= 50) return { text: 'text-amber-600', bar: 'bg-amber-500', label: 'Medium (50–79)' }
  return { text: 'text-rose-600', bar: 'bg-rose-500', label: 'Low (below 50)' }
}

async function fetchAllStores(): Promise<SavomartStore[]> {
  const all: SavomartStore[] = []
  for (let page = 1; page <= 20; page++) {
    const { data } = await api.get<SavomartStore[] | Paginated<SavomartStore>>('/stores/', { params: { page } })
    if (Array.isArray(data)) return data
    all.push(...(data.results ?? []))
    if (!data.next) break
  }
  return all
}

const GRID_CELLS = buildGridCells()
const GRID_CELL_BY_KEY = new Map(GRID_CELLS.map((c) => [c.key, c]))

type RunPhase = 'idle' | 'saving' | 'saved' | 'queuing' | 'running' | 'completed' | 'failed'

export default function AreaIntelligence() {
  // ---- search ----
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<LocationSearchResult[]>([])
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState<string | null>(null)
  const [showResults, setShowResults] = useState(false)

  // ---- mode / grid ----
  const [mode, setMode] = useState<'search' | 'grid'>('search')
  const [gridKeys, setGridKeys] = useState<Set<string>>(new Set())
  const [gridCells, setGridCells] = useState<GeoJsonGeometry[] | null>(null)

  // ---- selection / save / analysis ----
  const [selected, setSelected] = useState<LocationSearchResult | null>(null)
  const [savedArea, setSavedArea] = useState<Area | null>(null)
  const [phase, setPhase] = useState<RunPhase>('idle')
  const [runStatus, setRunStatus] = useState<AnalysisStatus | null>(null)
  const [analysisId, setAnalysisId] = useState<number | null>(null)
  const [analysis, setAnalysis] = useState<AreaAnalysis | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [searchParams] = useSearchParams()
  const [assignOpen, setAssignOpen] = useState(false)
  const [assignHotspotId, setAssignHotspotId] = useState<number | null>(null)

  // ---- map ----
  const [view, setView] = useState<MapViewTarget | null>(null)
  const viewKey = useRef(0)
  const [stores, setStores] = useState<SavomartStore[]>([])
  const [storesError, setStoresError] = useState<string | null>(null)
  const [showStores, setShowStores] = useState(true)

  const moveTo = useCallback((t: Omit<MapViewTarget, 'key'>) => {
    viewKey.current += 1
    setView({ ...t, key: viewKey.current })
  }, [])

  // ---- Savomart stores layer ----
  useEffect(() => {
    let cancelled = false
    fetchAllStores()
      .then((s) => !cancelled && setStores(s))
      .catch((e) => !cancelled && setStoresError(getErrorMessage(e, 'Could not load Savomart stores')))
    return () => {
      cancelled = true
    }
  }, [])

  // ---- debounced search (never triggers an analysis) ----
  useEffect(() => {
    const q = query.trim()
    if (q.length < 2 || (selected && q === selected.label)) {
      setResults([])
      setSearching(false)
      return
    }
    let cancelled = false
    setSearching(true)
    const t = setTimeout(async () => {
      try {
        const { data } = await api.get<{ results: LocationSearchResult[] }>('/areas/search/', { params: { q } })
        if (cancelled) return
        setResults(data.results ?? [])
        setSearchError(null)
        setShowResults(true)
      } catch (e) {
        if (!cancelled) {
          setResults([])
          setSearchError(getErrorMessage(e, 'Search failed'))
        }
      } finally {
        if (!cancelled) setSearching(false)
      }
    }, 350)
    return () => {
      cancelled = true
      clearTimeout(t)
    }
  }, [query, selected])

  // ---- deep link: /bd-manager/area-intelligence?analysis=ID opens an existing analysis ----
  useEffect(() => {
    const id = Number(searchParams.get('analysis'))
    if (Number.isInteger(id) && id > 0) {
      setAnalysisId(id)
      setPhase('running')
    }
  }, [searchParams])

  // ---- poll analysis status ----
  useEffect(() => {
    if (analysisId == null) return
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    let failures = 0
    const startedAt = Date.now()

    const tick = async () => {
      try {
        const { data } = await api.get<AnalysisStatusPayload>(`/areas/analyses/${analysisId}/status/`)
        if (cancelled) return
        failures = 0
        setRunStatus(data.status)
        if (data.status === 'COMPLETED') {
          const { data: full } = await api.get<AreaAnalysis>(`/areas/analyses/${analysisId}/`)
          if (cancelled) return
          setAnalysis(full)
          setSavedArea(full.area)
          setPhase('completed')
          if (full.area.boundary) moveTo({ bounds: boundsOf(full.area.boundary.geometry) })
          else moveTo({ center: toLatLng(full.area.center.coordinates), zoom: 14 })
          return
        }
        if (data.status === 'FAILED') {
          setActionError(data.error_message || 'Analysis failed.')
          setPhase('failed')
          return
        }
        setPhase('running')
      } catch (e) {
        if (cancelled) return
        failures += 1
        if (failures >= 5) {
          setActionError(getErrorMessage(e, 'Lost connection while checking analysis status'))
          setPhase('failed')
          return
        }
      }
      if (Date.now() - startedAt > POLL_TIMEOUT_MS) {
        setActionError('Analysis is taking longer than expected. Check the Analyses page later.')
        setPhase('failed')
        return
      }
      timer = setTimeout(tick, POLL_INTERVAL_MS)
    }
    void tick()

    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [analysisId, moveTo])

  const busy = phase === 'saving' || phase === 'queuing' || phase === 'running'

  // ---- handlers ----
  const resetRun = () => {
    setSavedArea(null)
    setAnalysis(null)
    setAnalysisId(null)
    setRunStatus(null)
    setActionError(null)
    setPhase('idle')
  }

  const selectResult = (r: LocationSearchResult) => {
    resetRun()
    setSelected(r)
    setQuery(r.label)
    setShowResults(false)
    setResults([])
    if (r.boundary) moveTo({ bounds: boundsOf(r.boundary) })
    else moveTo({ center: toLatLng(r.center.coordinates), zoom: 15 })
  }

  const toggleCell = useCallback(
    (key: string) => {
      if (savedArea || busy) return
      setGridKeys((prev) => {
        const next = new Set(prev)
        if (next.has(key)) next.delete(key)
        else next.add(key)
        return next
      })
      // editing cells invalidates a previously confirmed grid selection
      setGridCells(null)
      setSelected((s) => (s?.source === 'grid' ? null : s))
    },
    [savedArea, busy],
  )

  const useSelectedCells = () => {
    if (gridKeys.size === 0) return
    resetRun()
    const cells = [...gridKeys].map((k) => GRID_CELL_BY_KEY.get(k)).filter((c) => !!c)
    const polys = cells.map((c) => cellPolygon(c.box))
    const lons = cells.map((c) => (c.box[0] + c.box[2]) / 2)
    const lats = cells.map((c) => (c.box[1] + c.box[3]) / 2)
    const avg = (a: number[]) => a.reduce((x, y) => x + y, 0) / a.length
    const center = { type: 'Point' as const, coordinates: [avg(lons), avg(lats)] as [number, number] }
    setGridCells(polys)
    setSelected({
      label: `Grid selection (${polys.length} cells)`,
      pincode: null,
      locality: `Grid selection (${polys.length} cells)`,
      center,
      boundary: { type: 'MultiPolygon', coordinates: polys.map((p) => p.coordinates) },
      is_approximate: false,
      source: 'grid',
      attribution: '',
    })
    setQuery('')
  }

  const clearGrid = () => {
    resetRun()
    setGridKeys(new Set())
    setGridCells(null)
    setSelected((s) => (s?.source === 'grid' ? null : s))
  }

  const changeMode = (m: 'search' | 'grid') => {
    setMode(m)
    setShowResults(false)
  }

  const clearSelection = () => {
    resetRun()
    setSelected(null)
    setQuery('')
    setResults([])
  }

  const saveArea = async () => {
    if (!selected) return
    setActionError(null)
    setPhase('saving')
    try {
      const isGrid = selected.source === 'grid' && !!gridCells
      const payload = isGrid
        ? {
            name: `Grid area (${gridCells.length} cells)`,
            pincode: null,
            locality: null,
            selection_type: 'GRID',
            center: selected.center,
            boundary: null,
            is_approximate: false,
            source: 'grid',
            attribution: '',
            grid_cells: gridCells,
          }
        : null
      const { data } = await api.post<Area>('/areas/', payload ?? {
        name: selected.pincode ? `${selected.locality} - ${selected.pincode}` : selected.locality,
        pincode: selected.pincode,
        locality: selected.locality,
        selection_type: selected.boundary ? (selected.pincode ? 'PINCODE' : 'LOCALITY') : 'APPROXIMATE',
        center: selected.center,
        boundary: selected.boundary,
        is_approximate: selected.is_approximate,
        source: selected.source,
        attribution: selected.attribution,
      })
      setSavedArea(data)
      setPhase('saved')
    } catch (e) {
      setActionError(getErrorMessage(e, 'Could not save the area'))
      setPhase('idle')
    }
  }

  const runAnalysis = async () => {
    if (!savedArea) return
    setActionError(null)
    setAnalysis(null)
    setPhase('queuing')
    try {
      const { data } = await api.post<AreaAnalysis>('/areas/analyze/', { area_id: savedArea.id })
      setRunStatus(data.status)
      setAnalysisId(data.id)
      setPhase('running')
    } catch (e) {
      setActionError(getErrorMessage(e, 'Could not start the analysis'))
      setPhase('saved')
    }
  }

  const canRun = !!selected && !!savedArea && !busy
  const hotspots = useMemo(
    () =>
      [...(analysis?.hotspots ?? [])].sort((a, b) =>
        a.name.localeCompare(b.name, undefined, { numeric: true }),
      ),
    [analysis],
  )
  const nearbyStores = analysis?.data?.stores_nearby ?? []

  const focusHotspot = (h: AreaHotspot) => {
    if (h.geometry) {
      const b = boundsOf(h.geometry)
      moveTo({
        bounds: [
          [b.getSouth(), b.getWest()],
          [b.getNorth(), b.getEast()],
        ],
      })
      return
    }
    moveTo({ center: toLatLng(h.location.coordinates), zoom: 16 })
  }

  // Geometry to draw: saved area (authoritative) > raw search result.
  const drawGeometry: GeoJsonGeometry | null = savedArea?.boundary?.geometry ?? selected?.boundary ?? null
  const isApproximate = savedArea?.boundary?.is_approximate ?? selected?.is_approximate ?? false
  const gridMode = mode === 'grid'
  const centerLatLng = selected ? toLatLng(selected.center.coordinates) : null
  const geoKey = `${selected?.label ?? 'none'}-${savedArea?.id ?? 'unsaved'}`

  return (
    <Page>
      <PageHeader
        eyebrow="BD Manager"
        title="Area Intelligence"
        description="Search a pincode or locality in Chennai, inspect its boundary, save the area, then run an analysis when you are ready."
      />

      <div className="grid gap-6 lg:grid-cols-3">
        {/* ---------------- Map ---------------- */}
        <div className="space-y-3 lg:col-span-2">
          <div className="relative">
            <ChennaiMap className="h-[420px] lg:h-[600px]">
              <MapViewController target={view} />

              {gridMode && <GridLayer cells={GRID_CELLS} selectedKeys={gridKeys} onToggle={toggleCell} />}

              {drawGeometry && !gridMode && (
                <GeoJSON
                  key={geoKey}
                  data={drawGeometry as unknown as GeoJsonObject}
                  style={{
                    color: BRAND_PURPLE,
                    weight: 3,
                    dashArray: isApproximate ? '8 6' : undefined,
                    fillColor: BRAND_YELLOW,
                    // Keep outline; hide yellow fill once suitability sections are on the map
                    fillOpacity: hotspots.length > 0 ? 0 : 0.22,
                  }}
                />
              )}

              {selected && !gridMode && (isApproximate || !drawGeometry) && centerLatLng && (
                <>
                  <Marker position={centerLatLng} icon={approxIcon}>
                    <Popup>
                      <strong>{selected.label}</strong>
                      <br />
                      Approximate location — boundary is not official.
                    </Popup>
                  </Marker>
                  {!drawGeometry && (
                    <Circle
                      center={centerLatLng}
                      radius={800}
                      pathOptions={{ color: BRAND_PURPLE, dashArray: '6 6', fillColor: BRAND_YELLOW, fillOpacity: 0.2 }}
                    />
                  )}
                </>
              )}

              {showStores &&
                stores.map((s) => (
                  <Marker key={`store-${s.id}`} position={toLatLng(s.location.coordinates)} icon={storeIcon}>
                    <Popup>
                      <strong>{s.name}</strong>
                      <br />
                      {s.address || 'Savomart store'}
                      {s.pincode ? ` · ${s.pincode}` : ''}
                      {s.is_demo_data && (
                        <>
                          <br />
                          <em>Demo store location</em>
                        </>
                      )}
                    </Popup>
                  </Marker>
                ))}

              {hotspots.map((h) => {
                const suit = hotspotSuitability(h)
                const colors = SUITABILITY_STYLE[suit]
                return (
                  <GeoJSON
                    key={`section-poly-${h.id}`}
                    data={
                      (h.geometry ?? {
                        type: 'Point',
                        coordinates: h.location.coordinates,
                      }) as unknown as GeoJsonObject
                    }
                    style={
                      h.geometry
                        ? {
                            color: colors.stroke,
                            weight: 2,
                            fillColor: colors.fill,
                            fillOpacity: 0.45,
                          }
                        : { opacity: 0, fillOpacity: 0 }
                    }
                    eventHandlers={{ click: () => focusHotspot(h) }}
                  />
                )
              })}
              {hotspots.map((h) => {
                const suit = hotspotSuitability(h)
                const colors = SUITABILITY_STYLE[suit]
                return (
                  <Marker
                    key={`section-pin-${h.id}`}
                    position={toLatLng(h.location.coordinates)}
                    icon={sectionIcon(h.name, suit)}
                    zIndexOffset={1000}
                    eventHandlers={{ click: () => focusHotspot(h) }}
                  >
                    <Popup>
                      <strong>{h.name}</strong>
                      <br />
                      {colors.label}
                      {h.score != null ? ` · score ${Math.round(h.score)}` : ''}
                      <br />
                      {h.reason}
                    </Popup>
                  </Marker>
                )
              })}
            </ChennaiMap>

            {/* Map legend / layer toggle */}
            <div className="pointer-events-auto absolute left-3 top-3 z-[500] space-y-2 rounded-lg bg-white/95 p-3 text-xs shadow-card ring-1 ring-slate-200">
              <label className="flex cursor-pointer items-center gap-2 font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={showStores}
                  onChange={(e) => setShowStores(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
                />
                Savomart stores ({stores.length})
              </label>
              <div className="flex items-center gap-2 text-slate-600">
                <span className="inline-block h-3 w-5 rounded-sm border-2 border-brand" style={{ background: 'rgba(255,242,0,.35)' }} />
                Area boundary
              </div>
              <p className="font-semibold text-slate-700">Suitability</p>
              {(['HIGH', 'MEDIUM', 'LOW'] as const).map((key) => (
                <div key={key} className="flex items-center gap-2 text-slate-600">
                  <span
                    className="inline-block h-3 w-5 rounded-sm border"
                    style={{
                      background: SUITABILITY_STYLE[key].fill,
                      borderColor: SUITABILITY_STYLE[key].stroke,
                    }}
                  />
                  {SUITABILITY_STYLE[key].label}
                </div>
              ))}
              {storesError && <p className="max-w-[180px] text-rose-600">{storesError}</p>}
            </div>
          </div>
        </div>

        {/* ---------------- Side panel ---------------- */}
        <div className="space-y-6">
          <Card>
            <CardHeader title="1. Find an area" description="Pincode or locality, e.g. 600042 or Velachery." />
            <CardContent>
              <div className="mb-3 grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1 text-sm font-medium" role="tablist" aria-label="Selection mode">
                {(['search', 'grid'] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    role="tab"
                    aria-selected={mode === m}
                    onClick={() => changeMode(m)}
                    className={cn('flex items-center justify-center gap-1.5 rounded-md px-3 py-1.5 transition', mode === m ? 'bg-white text-brand shadow-sm' : 'text-slate-600 hover:text-slate-900')}
                  >
                    {m === 'search' ? <Search className="h-3.5 w-3.5" /> : <Grid3x3 className="h-3.5 w-3.5" />}
                    {m === 'search' ? 'Search' : 'Grid select'}
                  </button>
                ))}
              </div>

              {gridMode && (
                <div className="space-y-3 text-sm">
                  <p className="text-slate-600">Click cells on the map (about 1 km each) to select or deselect them.</p>
                  <p className="font-medium text-slate-900">{gridKeys.size} cell{gridKeys.size === 1 ? '' : 's'} selected</p>
                  {savedArea && <p className="text-xs text-slate-500">Area saved — clear the selection to pick new cells.</p>}
                  <div className="flex gap-2">
                    <Button className="flex-1" disabled={gridKeys.size === 0 || !!savedArea || busy} onClick={useSelectedCells}>
                      Use selected cells
                    </Button>
                    <Button variant="secondary" disabled={gridKeys.size === 0 || busy} onClick={clearGrid}>
                      Clear
                    </Button>
                  </div>
                </div>
              )}

              <div className="relative" hidden={gridMode}>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
                  <Input
                    aria-label="Search pincode or locality"
                    placeholder="Search pincode or locality..."
                    value={query}
                    onChange={(e) => {
                      setQuery(e.target.value)
                      setShowResults(true)
                    }}
                    onFocus={() => setShowResults(true)}
                    className="pl-9 pr-9"
                    autoComplete="off"
                  />
                  {(query || selected) && (
                    <button
                      type="button"
                      onClick={clearSelection}
                      aria-label="Clear search"
                      className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  )}
                </div>

                {showResults && query.trim().length >= 2 && !(selected && query === selected.label) && (
                  <ul className="absolute z-[600] mt-1 max-h-72 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-pop">
                    {searching && (
                      <li className="px-3 py-2">
                        <Spinner label="Searching..." />
                      </li>
                    )}
                    {!searching && searchError && <li className="px-3 py-2 text-sm text-rose-600">{searchError}</li>}
                    {!searching && !searchError && results.length === 0 && (
                      <li className="px-3 py-2 text-sm text-slate-500">No matching Chennai locality found.</li>
                    )}
                    {results.map((r, i) => (
                      <li key={`${r.label}-${i}`}>
                        <button
                          type="button"
                          onClick={() => selectResult(r)}
                          className="flex w-full items-start gap-2 px-3 py-2 text-left hover:bg-brand-50"
                        >
                          <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden />
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-sm font-medium text-slate-900">{r.label}</span>
                            <span className="block text-xs text-slate-500">
                              {r.boundary ? 'Boundary available' : 'Approximate location only'}
                              {r.is_approximate && r.boundary ? ' (approximate)' : ''}
                            </span>
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <p className="mt-3 text-xs text-slate-500">{gridMode ? 'Using cells only prepares the selection — save it, then run the analysis.' : 'Searching only previews the area'} — nothing is analysed until you click Run.</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="2. Selected area" />
            <CardContent>
              {!selected ? (
                <p className="text-sm text-slate-500">No area selected yet. Search and pick a result to see its details.</p>
              ) : (
                <div className="space-y-3 text-sm">
                  <div>
                    <p className="text-base font-semibold text-slate-900">{selected.locality}</p>
                    <p className="text-slate-500">{selected.label}</p>
                  </div>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
                    <div>
                      <dt className="text-xs uppercase tracking-wide text-slate-500">Pincode</dt>
                      <dd className="font-medium text-slate-900">{selected.pincode ?? '—'}</dd>
                    </div>
                    <div>
                      <dt className="text-xs uppercase tracking-wide text-slate-500">Centre</dt>
                      <dd className="font-medium text-slate-900">
                        {selected.center.coordinates[1].toFixed(4)}, {selected.center.coordinates[0].toFixed(4)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs uppercase tracking-wide text-slate-500">Boundary</dt>
                      <dd>
                        {selected.boundary ? (
                          <Badge tone={selected.is_approximate ? 'warning' : 'success'}>
                            {selected.is_approximate ? 'Approximate' : 'Polygon'}
                          </Badge>
                        ) : (
                          <Badge tone="warning">Approximate marker</Badge>
                        )}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs uppercase tracking-wide text-slate-500">Saved</dt>
                      <dd>{savedArea ? <Badge tone="success">Yes (#{savedArea.id})</Badge> : <Badge>Not yet</Badge>}</dd>
                    </div>
                  </dl>
                  {selected.attribution && <p className="text-xs italic text-slate-500">{selected.attribution}</p>}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="3. Save & analyse" />
            <CardContent className="space-y-3">
              <Button
                variant="secondary"
                className="w-full"
                disabled={!selected || !!savedArea || busy}
                loading={phase === 'saving'}
                onClick={saveArea}
              >
                {savedArea ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <Save className="h-4 w-4" />}
                {savedArea ? 'Area saved' : 'Save area'}
              </Button>
              <Button
                variant="accent"
                size="lg"
                className="w-full"
                disabled={!canRun}
                loading={phase === 'queuing' || phase === 'running'}
                onClick={runAnalysis}
              >
                {!busy && <Play className="h-4 w-4" />}
                {phase === 'running' ? 'Analysing...' : 'Run Area Analysis'}
              </Button>
              {!selected && <p className="text-xs text-slate-500">Select an area to enable saving.</p>}
              {selected && !savedArea && <p className="text-xs text-slate-500">Save the area first — analysis is enabled once it is saved.</p>}

              {(phase === 'running' || phase === 'queuing') && (
                <div className="flex items-center gap-2 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-800">
                  <Spinner className="h-4 w-4" />
                  <span>
                    Status: <StatusBadge status={runStatus ?? 'PENDING'} />{' '}
                    {runStatus === 'PENDING' ? 'Queued — waiting for a worker...' : 'Collecting map signals and scoring...'}
                  </span>
                </div>
              )}
              {actionError && (
                <div role="alert" className="flex items-start gap-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                  <span>{actionError}</span>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* ---------------- Report ---------------- */}
      <div className="mt-6">
        {analysis ? (
          <AnalysisReport
            analysis={analysis}
            hotspots={hotspots}
            nearbyStores={nearbyStores}
            onFocusHotspot={focusHotspot}
            onAssign={(hotspotId) => {
              setAssignHotspotId(hotspotId ?? null)
              setAssignOpen(true)
            }}
          />
        ) : (
          !selected && (
            <EmptyState
              icon={BarChart3}
              title="No analysis yet"
              description="Select an area, save it and run the analysis to see scores, suitability-coloured sections and assignment options here."
            />
          )
        )}
      </div>
      {analysis && assignOpen && (
        <AssignScoutingModal
          open
          onClose={() => setAssignOpen(false)}
          areaId={analysis.area.id}
          areaName={analysis.area.name}
          analysisId={analysis.id}
          hotspots={hotspots.map((h) => ({
            id: h.id,
            name: h.name,
            priority: h.priority,
            suitability: hotspotSuitability(h),
            score: h.score,
          }))}
          defaultHotspotId={assignHotspotId}
        />
      )}
    </Page>
  )
}

function AnalysisReport({
  analysis,
  hotspots,
  nearbyStores,
  onFocusHotspot,
  onAssign,
}: {
  analysis: AreaAnalysis
  hotspots: AreaHotspot[]
  nearbyStores: NearbyStore[]
  onFocusHotspot: (h: AreaHotspot) => void
  onAssign: (hotspotId?: number) => void
}) {
  const overall = scoreTone(analysis.overall_score)
  return (
    <Card>
      <CardHeader
        title={`Analysis report — ${analysis.area.name}`}
        description={analysis.completed_at ? `Completed ${new Date(analysis.completed_at).toLocaleString()}` : undefined}
        action={
          <div className="flex items-center gap-2">
            {analysis.is_demo_data && <Badge tone="warning">Demo data</Badge>}
            <StatusBadge status={analysis.status} />
            {analysis.status === 'COMPLETED' && (
              <Button size="sm" onClick={() => onAssign()}>
                <ClipboardPlus className="h-3.5 w-3.5" /> Assign areas
              </Button>
            )}
          </div>
        }
      />
      <CardContent className="space-y-6">
        {analysis.is_demo_data && (
          <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
            Some inputs came from clearly-labelled demo fallbacks (OSM or Savomart stores were unavailable, or this is a seeded sample). Treat scores as illustrative.
          </p>
        )}

        <div className="grid gap-6 lg:grid-cols-3">
          {/* Scores */}
          <div className="space-y-4">
            <div className="flex items-end gap-3">
              <span className={cn('text-5xl font-extrabold', overall.text)}>
                {analysis.overall_score != null ? Math.round(analysis.overall_score) : '—'}
              </span>
              <div className="pb-1">
                <p className="text-xs uppercase tracking-wide text-slate-500">Overall fitness / 100</p>
                <p className={cn('text-sm font-semibold', overall.text)}>{overall.label}</p>
              </div>
            </div>
            <div className="space-y-3">
              {Object.entries(analysis.component_scores).map(([key, value]) => {
                const tone = scoreTone(value)
                const weight = analysis.weights_used?.[key]
                return (
                  <div key={key}>
                    <div className="mb-1 flex justify-between text-xs">
                      <span className="font-medium text-slate-700">
                        {humanize(key)}
                        {weight != null && <span className="ml-1 text-slate-400">({Math.round(weight * 100)}%)</span>}
                      </span>
                      <span className="font-semibold text-slate-900">{Math.round(value)}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                      <div className={cn('h-full rounded-full', tone.bar)} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          {/* Strengths / risks / opportunities */}
          <div className="space-y-5 lg:col-span-2">
            <InsightList icon={CheckCircle2} title="Strengths" tone="text-emerald-600" items={analysis.strengths} empty="No standout strengths detected." />
            <InsightList icon={ShieldAlert} title="Risks" tone="text-rose-600" items={analysis.risks} empty="No major risks detected." />
            {analysis.opportunities.length > 0 && (
              <InsightList icon={Lightbulb} title="Opportunities" tone="text-brand" items={analysis.opportunities} empty="" />
            )}
          </div>
        </div>

        {(analysis.ai_explanation || analysis.explanation) && (
          <div className="rounded-lg bg-slate-50 p-4 text-sm text-slate-700">
            <p className="mb-1 font-semibold text-slate-900">
              {analysis.ai_explanation ? 'Area briefing' : 'How this score was calculated'}
            </p>
            <p className="whitespace-pre-line">{analysis.ai_explanation || analysis.explanation}</p>
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <div>
            <h4 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Target className="h-4 w-4 text-brand" aria-hidden /> Suitability sections (full map)
            </h4>
            {hotspots.length === 0 ? (
              <p className="text-sm text-slate-500">No sections were generated.</p>
            ) : (
              <ol className="space-y-2">
                {hotspots.map((h) => {
                  const suit = hotspotSuitability(h)
                  const colors = SUITABILITY_STYLE[suit]
                  return (
                    <li key={h.id} className="flex items-stretch gap-2">
                      <button
                        type="button"
                        onClick={() => onFocusHotspot(h)}
                        className="flex min-w-0 flex-1 items-start gap-3 rounded-lg border border-slate-200 p-3 text-left transition hover:border-brand-300 hover:bg-brand-50/60"
                      >
                        <span
                          className="flex h-7 min-w-7 shrink-0 items-center justify-center rounded-md px-1.5 text-[10px] font-extrabold text-white"
                          style={{ background: colors.fill, border: `2px solid ${colors.stroke}` }}
                        >
                          {h.name.replace(/^Area\s+/i, '')}
                        </span>
                        <span className="min-w-0">
                          <span className="block text-sm font-semibold text-slate-900">
                            {h.name}
                            <span className="ml-2 text-xs font-medium" style={{ color: colors.stroke }}>
                              {colors.label}
                              {h.score != null ? ` · ${Math.round(h.score)}` : ''}
                            </span>
                          </span>
                          <span className="block text-xs text-slate-500 line-clamp-2">{h.reason}</span>
                        </span>
                      </button>
                      {analysis.status === 'COMPLETED' && (
                        <Button
                          size="icon"
                          variant="secondary"
                          className="h-auto w-10"
                          aria-label={`Assign ${h.name}`}
                          title={`Assign ${h.name}`}
                          onClick={() => onAssign(h.id)}
                        >
                          <ClipboardPlus className="h-4 w-4" />
                        </Button>
                      )}
                    </li>
                  )
                })}
              </ol>
            )}
          </div>

          <div>
            <h4 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <StoreIcon className="h-4 w-4 text-brand" aria-hidden /> Nearest Savomart stores
            </h4>
            {nearbyStores.length === 0 ? (
              <p className="text-sm text-slate-500">No Savomart stores within the search radius.</p>
            ) : (
              <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                {nearbyStores.slice(0, 5).map((s) => (
                  <li key={s.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                    <span className="truncate text-slate-800">{s.name}</span>
                    <span className="shrink-0 font-medium text-slate-900">{(s.distance_m / 1000).toFixed(1)} km</span>
                  </li>
                ))}
              </ul>
            )}
            {analysis.missing_signals.length > 0 && (
              <p className="mt-3 text-xs text-slate-500">
                Missing signals (scored neutrally): {analysis.missing_signals.map(humanize).join(', ')}
              </p>
            )}
          </div>
        </div>

        {analysis.data_sources.length > 0 && (
          <p className="border-t border-slate-100 pt-3 text-xs text-slate-500">
            Data sources: {analysis.data_sources.map((d) => `${d.name ?? 'source'}${d.attribution ? ` (${d.attribution})` : ''}`).join(' · ')}
          </p>
        )}
      </CardContent>
    </Card>
  )
}

function InsightList({
  icon: Icon,
  title,
  tone,
  items,
  empty,
}: {
  icon: typeof CheckCircle2
  title: string
  tone: string
  items: string[]
  empty: string
}) {
  return (
    <div>
      <h4 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900">
        <Icon className={cn('h-4 w-4', tone)} aria-hidden /> {title}
      </h4>
      {items.length === 0 ? (
        <p className="text-sm text-slate-500">{empty}</p>
      ) : (
        <ul className="space-y-1.5 text-sm text-slate-700">
          {items.map((t, i) => (
            <li key={i} className="flex gap-2">
              <span className={cn('mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-current', tone)} aria-hidden />
              <span>{t}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
