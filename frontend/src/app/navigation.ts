import type { ComponentType } from 'react'
import {
  BarChart3,
  Building2,
  ClipboardCheck,
  ClipboardList,
  FilePlus2,
  GitCompare,
  LayoutDashboard,
  ListChecks,
  MapPinned,
  Radar,
  Target,
  ThumbsUp,
  Users,
  type LucideProps,
} from 'lucide-react'
import { Role, ROLE_BASE_PATH } from '@/types'

export interface NavItem {
  label: string
  /** Path relative to the role base path ('' = dashboard). */
  path: string
  icon: ComponentType<LucideProps>
  /** Short description reused on dashboards as "next actions". */
  description: string
}

export const NAV_BY_ROLE: Record<Role, NavItem[]> = {
  [Role.ADMINISTRATOR]: [
    { label: 'Dashboard', path: '', icon: LayoutDashboard, description: 'Admin overview' },
    { label: 'Users', path: 'users', icon: Users, description: 'Add, disable or delete operational users' },
  ],
  [Role.BD_MANAGER]: [
    { label: 'Dashboard', path: '', icon: LayoutDashboard, description: 'Pipeline overview and priorities' },
    { label: 'Area Intelligence', path: 'area-intelligence', icon: Radar, description: 'Search a pincode or locality and review market signals' },
    { label: 'Analyses', path: 'analyses', icon: BarChart3, description: 'Track area analyses and open reports' },
    { label: 'Properties', path: 'properties', icon: Building2, description: 'Review submitted properties and move them through the pipeline' },
    { label: 'Compare', path: 'compare', icon: GitCompare, description: 'Side-by-side comparison of areas and properties' },
    { label: 'Catchments', path: 'catchments', icon: MapPinned, description: 'Request and follow catchment studies' },
    { label: 'Recommendations', path: 'recommendations', icon: ThumbsUp, description: 'Final expansion recommendations' },
  ],
  [Role.BD_EXECUTIVE]: [
    { label: 'Dashboard', path: '', icon: LayoutDashboard, description: 'Your scouting overview' },
    { label: 'My Assignments', path: 'assignments', icon: ClipboardList, description: 'Areas assigned to you for scouting' },
    { label: 'Register Property', path: 'register-property', icon: FilePlus2, description: 'Capture a new property with details and photos' },
  ],
  [Role.SURVEY_MANAGER]: [
    { label: 'Dashboard', path: '', icon: LayoutDashboard, description: 'Catchment survey overview' },
    { label: 'Requests', path: 'requests', icon: Target, description: 'Incoming catchment study requests' },
  ],
  [Role.SURVEY_EXECUTIVE]: [
    { label: 'Dashboard', path: '', icon: LayoutDashboard, description: 'Your field survey overview' },
    { label: 'My Tasks', path: 'tasks', icon: ListChecks, description: 'Survey lanes assigned to you' },
    { label: 'Survey Form', path: 'survey', icon: ClipboardCheck, description: 'Record on-ground observations' },
  ],
}

export function navHref(role: Role, item: NavItem): string {
  const base = ROLE_BASE_PATH[role]
  return item.path ? `${base}/${item.path}` : base
}
