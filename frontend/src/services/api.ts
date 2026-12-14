import axios, { AxiosError } from 'axios'

/**
 * Empty / unset  -> same-origin "/api" (Vite proxy in dev, nginx in docker/prod)
 * Absolute URL   -> e.g. VITE_API_BASE_URL=http://localhost:8000/api
 *                   (a bare origin like http://localhost:8000 gets "/api" appended)
 */
function resolveBaseUrl(): string {
  const raw = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, '')
  if (!raw) return '/api'
  return /\/api$/.test(raw) ? raw : `${raw}/api`
}

export const API_BASE_URL = resolveBaseUrl()

/** Origin used for /media files when the API lives on another host. */
const API_ORIGIN = /^https?:\/\//.test(API_BASE_URL) ? new URL(API_BASE_URL).origin : ''

export function mediaUrl(path?: string | null): string {
  if (!path) return ''
  if (/^https?:\/\//.test(path)) return path
  return `${API_ORIGIN}${path.startsWith('/') ? path : `/${path}`}`
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30_000,
  headers: { Accept: 'application/json' },
})

/** Pulls a readable message out of a DRF error payload. */
export function getErrorMessage(error: unknown, fallback = 'Something went wrong'): string {
  if (axios.isAxiosError(error)) {
    const data = (error as AxiosError<unknown>).response?.data as
      | Record<string, unknown>
      | string
      | undefined
    if (typeof data === 'string' && data.length < 300) return data
    if (data && typeof data === 'object') {
      if (typeof data.detail === 'string') return data.detail
      const first = Object.entries(data)[0]
      if (first) {
        const [key, val] = first
        const msg = Array.isArray(val) ? val.join(' ') : String(val)
        return key === 'non_field_errors' ? msg : `${key}: ${msg}`
      }
    }
    if (error.code === 'ERR_NETWORK') return 'Cannot reach the SiteScout API. Is the backend running?'
    return error.message || fallback
  }
  return error instanceof Error ? error.message : fallback
}

export default api

/** DRF list endpoints are paginated (page size 25) - some screens need every row. */
export async function listAll<T>(
  path: string,
  params: Record<string, string | number | undefined> = {},
  maxPages = 10,
): Promise<T[]> {
  const out: T[] = []
  for (let page = 1; page <= maxPages; page++) {
    const { data } = await api.get<T[] | { results: T[]; next: string | null }>(path, {
      params: { ...params, page },
    })
    if (Array.isArray(data)) return data
    out.push(...(data.results ?? []))
    if (!data.next) break
  }
  return out
}

/** Handles both paginated and bare-array list responses. */
export function resultsOf<T>(data: T[] | { results?: T[] }): T[] {
  return Array.isArray(data) ? data : (data.results ?? [])
}
