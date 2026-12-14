/** Roles - values match backend `accounts.User.role`. */
export enum Role {
  ADMINISTRATOR = 'ADMINISTRATOR',
  BD_MANAGER = 'BD_MANAGER',
  BD_EXECUTIVE = 'BD_EXECUTIVE',
  SURVEY_MANAGER = 'SURVEY_MANAGER',
  SURVEY_EXECUTIVE = 'SURVEY_EXECUTIVE',
}

export const ROLE_LABELS: Record<Role, string> = {
  [Role.ADMINISTRATOR]: 'Administrator',
  [Role.BD_MANAGER]: 'BD Manager',
  [Role.BD_EXECUTIVE]: 'BD Executive',
  [Role.SURVEY_MANAGER]: 'Survey Manager',
  [Role.SURVEY_EXECUTIVE]: 'Survey Executive',
}

/** URL prefix per role. */
export const ROLE_BASE_PATH: Record<Role, string> = {
  [Role.ADMINISTRATOR]: '/admin',
  [Role.BD_MANAGER]: '/bd-manager',
  [Role.BD_EXECUTIVE]: '/bd-executive',
  [Role.SURVEY_MANAGER]: '/survey-manager',
  [Role.SURVEY_EXECUTIVE]: '/survey-executive',
}

export interface User {
  id: number | string
  email: string
  role: Role
  display_name: string
  username?: string
  first_name?: string
  last_name?: string
  is_demo?: boolean
  is_active?: boolean
  date_joined?: string
}

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export type PropertyStatus =
  | 'DRAFT'
  | 'SUBMITTED'
  | 'UNDER_REVIEW'
  | 'MORE_INFO_REQUIRED'
  | 'SHORTLISTED'
  | 'CATCHMENT_STUDY_REQUESTED'
  | 'CATCHMENT_STUDY_COMPLETED'
  | 'APPROVED'
  | 'ON_HOLD'
  | 'REJECTED'
  | 'RECOMMENDED_FOR_EXPANSION'

export type AnalysisStatus = 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED'

export type SurveyTaskStatus =
  | 'PENDING'
  | 'ASSIGNED'
  | 'IN_PROGRESS'
  | 'SUBMITTED'
  | 'UNDER_REVIEW'
  | 'CORRECTION_REQUIRED'
  | 'APPROVED'
  | 'REJECTED'

export type CatchmentRequestStatus =
  | 'PENDING'
  | 'PLANNING'
  | 'IN_PROGRESS'
  | 'REPORT_READY'
  | 'COMPLETED'
  | 'CANCELLED'
  | 'REUSED'

export type AssignmentStatus = 'PENDING' | 'IN_PROGRESS' | 'COMPLETED' | 'CANCELLED'

export type AnyStatus =
  | PropertyStatus
  | AnalysisStatus
  | SurveyTaskStatus
  | CatchmentRequestStatus
  | AssignmentStatus
  | string

/* ---------------- Area Intelligence ---------------- */

export type GeoJsonGeometry =
  | { type: 'Point'; coordinates: [number, number] }
  | { type: 'Polygon'; coordinates: number[][][] }
  | { type: 'MultiPolygon'; coordinates: number[][][][] }

/** GET /areas/search/ result item. Coordinates are [lon, lat]. */
export interface LocationSearchResult {
  label: string
  pincode: string | null
  locality: string
  center: { type: 'Point'; coordinates: [number, number] }
  boundary: GeoJsonGeometry | null
  is_approximate: boolean
  source: string
  attribution: string
}

export interface AreaBoundaryInfo {
  geometry: GeoJsonGeometry
  source: string
  is_approximate: boolean
  attribution: string
}

export interface Area {
  id: number
  name: string
  pincode: string | null
  locality: string | null
  selection_type: string
  center: { type: 'Point'; coordinates: [number, number] }
  boundary: AreaBoundaryInfo | null
  created_at: string
  updated_at: string
}

export type AreaSuitability = 'HIGH' | 'MEDIUM' | 'LOW'

export interface AreaHotspot {
  id: number
  name: string
  location: { type: 'Point'; coordinates: [number, number] }
  geometry?: GeoJsonGeometry | null
  score?: number | null
  suitability?: AreaSuitability
  reason: string
  supporting_data: Record<string, unknown>
  /** 1 = HIGH (green), 2 = MEDIUM (orange), 3 = LOW (red) */
  priority: number
}

export interface NearbyStore {
  id: number
  name: string
  pincode?: string
  distance_m: number
  distance_source?: string
  is_demo_data?: boolean
  coordinates: [number, number]
}

export interface AreaAnalysis {
  id: number
  area: Area
  status: AnalysisStatus
  overall_score: number | null
  component_scores: Record<string, number>
  weights_used: Record<string, number>
  strengths: string[]
  risks: string[]
  opportunities: string[]
  explanation: string
  ai_explanation: string | null
  ai_metadata: Record<string, unknown>
  missing_signals: string[]
  data_sources: { name?: string; attribution?: string; is_demo_data?: boolean }[]
  is_demo_data: boolean
  error_message: string
  started_at: string | null
  completed_at: string | null
  created_at: string
  hotspots: AreaHotspot[]
  data?: {
    feature_counts: Record<string, number>
    stores_nearby: NearbyStore[]
  } | null
}

export interface AnalysisStatusPayload {
  id: number
  status: AnalysisStatus
  overall_score: number | null
  error_message: string
  completed_at: string | null
  is_demo_data: boolean
}

export interface SavomartStore {
  id: number
  name: string
  address: string
  pincode: string
  location: { type: 'Point'; coordinates: [number, number] }
  is_operational: boolean
  is_demo_data: boolean
}

/* ---------------- Shared ---------------- */

export type Priority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT'
export const PRIORITIES: Priority[] = ['LOW', 'MEDIUM', 'HIGH', 'URGENT']

export interface GeoPoint {
  type: 'Point'
  coordinates: [number, number]
}

/* ---------------- Scouting ---------------- */

export interface ScoutingAssignment {
  id: number
  area: number
  area_summary: {
    id: number
    name: string
    pincode: string | null
    locality: string | null
    center: GeoPoint | null
  }
  area_analysis: number | null
  analysis_summary: { id: number; status: AnalysisStatus; overall_score: number | null } | null
  hotspot: number | null
  hotspot_summary: {
    id: number
    name: string
    priority: number | null
    reason: string
    location: GeoPoint | null
  } | null
  assigned_to: User
  assigned_by: User
  priority: Priority
  instructions: string
  notes: string
  due_date: string | null
  status: AssignmentStatus
  completed_at: string | null
  properties_count: number
  created_at: string
  updated_at: string
}

/* ---------------- Properties ---------------- */

export type OccupancyStatus = 'VACANT' | 'OCCUPIED'

export interface PropertyPhoto {
  id: number
  image: string
  caption: string
  uploaded_at: string
}

export interface PropertyEvaluation {
  id: number
  property: number
  score: number
  component_scores: Record<string, number>
  strengths: string[]
  risks: string[]
  opportunities: string[]
  recommendation: string
  explanation: string
  ai_summary: string | null
  is_demo_data: boolean
  created_at: string
}

/** GET /properties/ item. DRF serialises decimals as strings. */
export interface Property {
  id: number
  reference_name: string
  address: string
  locality: string
  pincode: string
  location: GeoPoint
  latitude: number | null
  longitude: number | null
  monthly_rent: string | null
  rent_is_mock: boolean
  building_area_sqft: string
  frontage_ft: string | null
  property_type: string
  occupancy_status: OccupancyStatus
  status: PropertyStatus
  is_draft: boolean
  scouting_assignment: number | null
  created_by: string | number
  created_by_name: string
  latest_score: number | null
  latest_recommendation: string | null
  created_at: string
  updated_at: string
}

export interface PropertyDetail extends Property {
  floor: string
  road_width_ft: string | null
  road_accessibility: string
  parking_available: boolean
  owner_contact: string | null
  comments: string
  photos: PropertyPhoto[]
  latest_evaluation: PropertyEvaluation | null
  allowed_next_statuses: PropertyStatus[]
  open_catchment_request: { id: number; status: CatchmentRequestStatus } | null
}

export interface PropertyComparisonRow {
  id: number
  reference_name: string
  locality: string
  pincode: string
  status: PropertyStatus
  monthly_rent: number | null
  rent_is_mock: boolean
  rent_per_sqft: number | null
  building_area_sqft: number
  frontage_ft: number | null
  road_width_ft: number | null
  parking_available: boolean
  occupancy_status: OccupancyStatus
  evaluation: {
    id: number
    score: number
    recommendation: string
    component_scores: Record<string, number>
    strengths: string[]
    risks: string[]
    is_demo_data: boolean
  } | null
  nearest_store_m: number | null
  catchment: {
    report_id: number
    estimated_households: number | null
    total_shops: number | null
    supermarkets: number | null
  } | null
}

export interface PropertyComparison {
  properties: PropertyComparisonRow[]
  highlights: Record<string, number | null>
  ranking: number[]
}

/* ---------------- Reports ---------------- */

export interface Recommendation {
  id: number
  property: number
  property_summary: {
    id: number
    reference_name: string
    address: string
    locality: string
    pincode: string
    status: PropertyStatus
    monthly_rent: number | null
    building_area_sqft: number
    latitude: number | null
    longitude: number | null
  }
  area_analysis: number | null
  area_analysis_score: number | null
  property_evaluation: number | null
  evaluation_score: number | null
  catchment_report: number | null
  strengths: unknown[]
  risks: unknown[]
  reason: string
  supporting_evidence: Record<string, unknown>
  cost_details: Record<string, unknown>
  decided_by: User
  status: string
  created_at: string
}

/* ---------------- Catchments ---------------- */

export interface CatchmentRequest {
  id: number
  area: number | null
  area_id: number | null
  property: number | null
  property_id: number | null
  target_type: 'AREA' | 'PROPERTY'
  target_name: string
  purpose: string
  priority: Priority
  instructions: string
  status: CatchmentRequestStatus
  reuse_of: number | null
  reuse_rationale: string
  requested_by: User
  has_boundary: boolean
  report_id: number | null
  created_at: string
  updated_at: string
}

export interface ReuseCandidate {
  report_id: number
  survey_request_id: number
  target_name: string
  overlap: number
  age_days: number
  completeness: number
  report_created_at: string
  eligible: boolean
  reasons: string[]
}

export interface CatchmentRequestDetail extends CatchmentRequest {
  boundary: GeoJsonGeometry | null
  target: {
    type: 'AREA' | 'PROPERTY'
    id: number
    name: string
    pincode?: string | null
    locality?: string | null
    address?: string
    status?: PropertyStatus
    center: GeoPoint | null
  }
  tasks_summary: { total: number; by_status: Record<string, number> }
  report: {
    id: number
    created_at: string
    reused: boolean
    totals: Record<string, number | null>
  } | null
  reuse_suggestion: {
    policy: { max_age_days: number; min_overlap: number; min_completeness: number }
    recommended: ReuseCandidate | null
    candidates: ReuseCandidate[]
  }
}

export interface CatchmentReport {
  id: number
  survey_request: number
  target_type: string
  target_name: string
  totals: Record<string, number | null>
  traffic_indicators: Record<string, unknown>
  opportunities: string[]
  risks: string[]
  coverage: Record<string, unknown>
  data_quality: { completeness?: number; warnings?: string[] } & Record<string, unknown>
  survey_date_range: { start?: string; end?: string }
  explanation: string
  ai_summary: string | null
  created_at: string
  generated_by_name: string | null
}

/* ---------------- Surveys ---------------- */

export interface SurveyTask {
  id: number
  survey_request: number
  request_summary: {
    id: number
    status: CatchmentRequestStatus
    target_type: string
    target_name: string
    purpose: string
    location?: GeoPoint | null
  }
  catchment_boundary: GeoJsonGeometry | null
  lane_name: string
  lane_geometry: GeoJsonGeometry | { type: 'LineString'; coordinates: number[][] } | null
  assigned_to: User | null
  assigned_by: User
  priority: Priority
  due_date: string | null
  instructions: string
  status: SurveyTaskStatus
  response_id: number | null
  response_is_draft: boolean | null
  created_at: string
  updated_at: string
}

export interface SurveyPhoto {
  id: number
  image: string
  category: string
  caption: string
  uploaded_at: string
}

export interface SurveyResponse {
  id: number
  task: number
  task_summary: { id: number; lane_name: string; status: SurveyTaskStatus }
  gps_location: GeoPoint | null
  latitude: number | null
  longitude: number | null
  survey_date: string
  road_type: string
  road_width: string | null
  road_condition: string
  accessibility: string
  houses_count: number | null
  apartment_buildings: number | null
  estimated_households: number | null
  grocery_shops: number | null
  supermarkets: number | null
  vegetable_shops: number | null
  pharmacies: number | null
  other_shops: number | null
  vacant_commercial: number | null
  foot_traffic: string
  vehicle_traffic: string
  parking: string
  public_transport: string
  pedestrian_access: string
  notes: string
  is_draft: boolean
  review_comment: string
  reviewed_by_name: string | null
  photos: SurveyPhoto[]
  missing_for_submit: string[]
  created_at: string
  updated_at: string
  submitted_at: string | null
}
