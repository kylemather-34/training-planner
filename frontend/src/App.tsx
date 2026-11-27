import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { IosInstallHint } from './components/IosInstallHint'
import { ProtectedRoute } from './components/ProtectedRoute'
import { AuthCallbackPage } from './pages/AuthCallback'
import { LoginPage } from './pages/Login'
import { OnboardingPage } from './pages/Onboarding'
import { PlanCalendarPage } from './pages/PlanCalendar'
import { SettingsPage } from './pages/Settings'
import { WorkoutDetailPage } from './pages/WorkoutDetail'

export default function App() {
  return (
    <BrowserRouter>
      <IosInstallHint />
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/auth/callback" element={<AuthCallbackPage />} />
        <Route
          path="/onboarding"
          element={
            <ProtectedRoute>
              <OnboardingPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <PlanCalendarPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/workouts/:id"
          element={
            <ProtectedRoute>
              <WorkoutDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/settings"
          element={
            <ProtectedRoute>
              <SettingsPage />
            </ProtectedRoute>
          }
        />
      </Routes>
    </BrowserRouter>
  )
}
