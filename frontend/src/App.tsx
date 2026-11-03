import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import { useAuth } from './lib/auth'
import { justSignedOut } from './lib/signOutFlag'
import VerifyEmail from './pages/auth/VerifyEmail'
import CheckEmail from './pages/auth/CheckEmail'
import { useReceptionistAuth } from './lib/receptionistAuth'
import Login from './pages/auth/Login'
import Landing from './pages/Landing'
import About from './pages/About'
import Contact from './pages/Contact'
import Register from './pages/auth/Register'
import CompleteProfile from './pages/auth/CompleteProfile'
import ReceptionistLogin from './pages/auth/ReceptionistLogin'
import ReceptionistRegister from './pages/auth/ReceptionistRegister'
import ReceptionistDashboard from './pages/app/ReceptionistDashboard'
import ReceptionistRegisterPatient from './pages/app/ReceptionistRegisterPatient'
import ReceptionistPatients from './pages/app/ReceptionistPatients'
import ReceptionistReferrals from './pages/app/ReceptionistReferrals'
import ReceptionistProfile from './pages/app/ReceptionistProfile'
import Dashboard from './pages/app/Dashboard'
import Patients from './pages/app/Patients'
import PatientDetail from './pages/app/PatientDetail'
import ReportPage from './pages/app/Report'
import PatientCardPage from './pages/app/PatientCard'
import ReferralPage from './pages/app/Referral'
import ProfilePage from './pages/app/Profile'
import ActivityPage from './pages/app/Activity'
import { DoodleBackground } from './components/DoodleBackground'
import EvaluationPage from './pages/app/Evaluation'
import ForgotPassword from './pages/auth/ForgotPassword'
import ResetPassword from './pages/auth/ResetPassword'
import Privacy from './pages/Privacy'
import Terms from './pages/Terms'
import NotFound from './pages/NotFound'
import { usePageTitle } from './hooks/usePageTitle'

function RequireAuth({ children }: { children: ReactNode }) {
  const { doctor, loading } = useAuth()
  if (loading) return <LoadingScreen />
  if (!doctor) return <Navigate to={justSignedOut() ? '/' : '/login'} replace />
  return <>{children}</>
}

function RequireProfile({ children }: { children: ReactNode }) {
  const { doctor, loading } = useAuth()
  if (loading) return <LoadingScreen />
  if (!doctor) return <Navigate to={justSignedOut() ? '/' : '/login'} replace />
  if (!doctor.profile_complete) return <Navigate to="/complete-profile" replace />
  return <>{children}</>
}

function RequireReceptionist({ children }: { children: ReactNode }) {
  const { receptionist, loading } = useReceptionistAuth()
  if (loading) return <LoadingScreen />
  if (!receptionist)
    return <Navigate to={justSignedOut() ? '/' : '/receptionist/login'} replace />
  return <>{children}</>
}

function LoadingScreen() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-graphite">
        Loading
      </p>
    </div>
  )
}

export default function App() {
  usePageTitle()
  return (
    <>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[200] focus:border focus:border-seal focus:bg-white focus:px-4 focus:py-2 focus:font-mono focus:text-[11px] focus:uppercase focus:tracking-[0.14em] focus:text-seal"
      >
        Skip to content
      </a>
      <DoodleBackground />
      <main id="main-content" tabIndex={-1} className="outline-none">
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/about" element={<About />} />
        <Route path="/contact" element={<Contact />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/terms" element={<Terms />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/check-email" element={<CheckEmail />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/receptionist/login" element={<ReceptionistLogin />} />
        <Route path="/receptionist/register" element={<ReceptionistRegister />} />

        <Route
          path="/receptionist"
          element={
            <RequireReceptionist>
              <ReceptionistDashboard />
            </RequireReceptionist>
          }
        />
        <Route
          path="/receptionist/patients/new"
          element={
            <RequireReceptionist>
              <ReceptionistRegisterPatient />
            </RequireReceptionist>
          }
        />
        <Route
          path="/receptionist/patients"
          element={
            <RequireReceptionist>
              <ReceptionistPatients />
            </RequireReceptionist>
          }
        />
        <Route
          path="/receptionist/referrals"
          element={
            <RequireReceptionist>
              <ReceptionistReferrals />
            </RequireReceptionist>
          }
        />
        <Route
          path="/receptionist/profile"
          element={
            <RequireReceptionist>
              <ReceptionistProfile />
            </RequireReceptionist>
          }
        />

        <Route
          path="/complete-profile"
          element={
            <RequireAuth>
              <CompleteProfile />
            </RequireAuth>
          }
        />

        <Route
          path="/app"
          element={
            <RequireProfile>
              <Dashboard />
            </RequireProfile>
          }
        />
        <Route
          path="/app/patients"
          element={
            <RequireProfile>
              <Patients />
            </RequireProfile>
          }
        />
        <Route
          path="/app/evaluation"
          element={
            <RequireProfile>
              <EvaluationPage />
            </RequireProfile>
          }
        />
        <Route
          path="/app/profile"
          element={
            <RequireProfile>
              <ProfilePage />
            </RequireProfile>
          }
        />
        <Route
          path="/app/activity"
          element={
            <RequireProfile>
              <ActivityPage />
            </RequireProfile>
          }
        />
        <Route
          path="/app/patients/:id"
          element={
            <RequireProfile>
              <PatientDetail />
            </RequireProfile>
          }
        />
        <Route
          path="/app/sessions/:sessionId/report"
          element={
            <RequireProfile>
              <ReportPage />
            </RequireProfile>
          }
        />
        <Route
          path="/app/sessions/:sessionId/card"
          element={
            <RequireProfile>
              <PatientCardPage />
            </RequireProfile>
          }
        />
        <Route
          path="/app/sessions/:sessionId/referral"
          element={
            <RequireProfile>
              <ReferralPage />
            </RequireProfile>
          }
        />

        <Route path="*" element={<NotFound />} />
      </Routes>
      </main>
    </>
  )
}
