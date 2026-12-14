import { createBrowserRouter } from 'react-router-dom'
import AppLayout from '@/layouts/AppLayout'
import { Role } from '@/types'
import { HomeRedirect, ProtectedRoute } from './ProtectedRoute'

import LoginPage from '@/pages/LoginPage'
import NotFoundPage from '@/pages/NotFoundPage'

import BdManagerDashboard from '@/pages/bd-manager/Dashboard'
import AreaIntelligence from '@/pages/bd-manager/AreaIntelligence'
import Analyses from '@/pages/bd-manager/Analyses'
import Properties from '@/pages/bd-manager/Properties'
import Compare from '@/pages/bd-manager/Compare'
import Catchments from '@/pages/bd-manager/Catchments'
import Recommendations from '@/pages/bd-manager/Recommendations'

import BdExecutiveDashboard from '@/pages/bd-executive/Dashboard'
import MyAssignments from '@/pages/bd-executive/MyAssignments'
import RegisterProperty from '@/pages/bd-executive/RegisterProperty'

import SurveyManagerDashboard from '@/pages/survey-manager/Dashboard'
import Requests from '@/pages/survey-manager/Requests'
import RequestDetail from '@/pages/survey-manager/RequestDetail'

import SurveyExecutiveDashboard from '@/pages/survey-executive/Dashboard'
import MyTasks from '@/pages/survey-executive/MyTasks'
import SurveyForm from '@/pages/survey-executive/SurveyForm'

import AdminDashboard from '@/pages/admin/Dashboard'
import AdminUsersPage from '@/pages/admin/Users'

export const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  {
    // Authenticated app shell — each role only reaches its own routes.
    element: <ProtectedRoute />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { path: '/', element: <HomeRedirect /> },
          {
            path: '/admin',
            element: <ProtectedRoute allow={Role.ADMINISTRATOR} />,
            children: [
              { index: true, element: <AdminDashboard /> },
              { path: 'users', element: <AdminUsersPage /> },
            ],
          },
          {
            path: '/bd-manager',
            element: <ProtectedRoute allow={Role.BD_MANAGER} />,
            children: [
              { index: true, element: <BdManagerDashboard /> },
              { path: 'area-intelligence', element: <AreaIntelligence /> },
              { path: 'analyses', element: <Analyses /> },
              { path: 'properties', element: <Properties /> },
              { path: 'compare', element: <Compare /> },
              { path: 'catchments', element: <Catchments /> },
              { path: 'recommendations', element: <Recommendations /> },
            ],
          },
          {
            path: '/bd-executive',
            element: <ProtectedRoute allow={Role.BD_EXECUTIVE} />,
            children: [
              { index: true, element: <BdExecutiveDashboard /> },
              { path: 'assignments', element: <MyAssignments /> },
              { path: 'register-property', element: <RegisterProperty /> },
            ],
          },
          {
            path: '/survey-manager',
            element: <ProtectedRoute allow={Role.SURVEY_MANAGER} />,
            children: [
              { index: true, element: <SurveyManagerDashboard /> },
              { path: 'requests', element: <Requests /> },
              { path: 'requests/:requestId', element: <RequestDetail /> },
            ],
          },
          {
            path: '/survey-executive',
            element: <ProtectedRoute allow={Role.SURVEY_EXECUTIVE} />,
            children: [
              { index: true, element: <SurveyExecutiveDashboard /> },
              { path: 'tasks', element: <MyTasks /> },
              { path: 'survey', element: <SurveyForm /> },
              { path: 'survey/:taskId', element: <SurveyForm /> },
            ],
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
])
