import { lazy, Suspense } from 'react'
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ChatProvider } from './context/ChatContext'
import AppLayout from './components/layout/AppLayout'
import LandingPage from './pages/LandingPage'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/student/DashboardPage'
import ChatPage from './pages/student/ChatPage'
import ProfilePage from './pages/student/ProfilePage'
import AdminDashboardPage from './pages/admin/AdminDashboardPage'
import DocumentsPage from './pages/admin/DocumentsPage'
import DatasetPage from './pages/admin/DatasetPage'
import CalendarPage from './pages/admin/CalendarPage'
import PromptsManagementPage from './pages/admin/PromptsManagementPage'
import SettingsPage from './pages/admin/SettingsPage'
import UsersPage from './pages/admin/UsersPage'
import AdminProfilePage from './pages/admin/AdminProfilePage'
import AuditLogPage from './pages/admin/AuditLogPage'
import AnnouncementsManagementPage from './pages/admin/AnnouncementsManagementPage'
import IngestionIntroPage from './pages/admin/IngestionIntroPage'
import IngestionWizardPage from './features/ingestion/IngestionWizardPage'
// Roadmap 5.5: the living styleguide is a dev-only page and the largest single
// route module. Lazy-loading it keeps it out of the demo/production entry chunk.
const StyleguidePage = lazy(() => import('./pages/dev/StyleguidePage'))
// Design candidate for the public landing. Kept on its own route until approved.
const LandingPreviewPage = lazy(() => import('./pages/LandingPreviewPage'))

function ProtectedRoute({ children, requiredRole, requiresSuper }) {
  const { currentUser } = useAuth()
  const location = useLocation()
  if (!currentUser) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  if (requiredRole && currentUser.role !== requiredRole) {
    return <Navigate to={currentUser.role === 'admin' ? '/admin' : '/chat'} replace />
  }
  if (requiresSuper && currentUser.admin_level !== 'super') {
    // Faculty admins get bounced back to their dashboard if they reach a
    // super-only route via direct URL.
    return <Navigate to="/admin" replace />
  }
  return children
}

function AppRoutes() {
  const { currentUser } = useAuth()
  return (
    <Routes>
      {/* Public landing page at / — the redesigned landing now owns the root. */}
      <Route
        path="/"
        element={
          <Suspense
            fallback={
              <div className="p-6 text-sm text-muted">در حال بارگذاری پیش‌نمایش…</div>
            }
          >
            <LandingPreviewPage />
          </Suspense>
        }
      />

      {/* Previous landing, kept intact and reachable for comparison/rollback. */}
      <Route path="/landing-classic" element={<LandingPage />} />

      {/* Old preview URL now lives at the root. */}
      <Route path="/landing-preview" element={<Navigate to="/" replace />} />

      {/* Public login page with ?next= support & role-based bounce if authed */}
      <Route path="/login" element={
        currentUser
          ? <Navigate to={currentUser.role === 'admin' ? '/admin' : '/chat'} replace />
          : <LoginPage />
      } />

      <Route element={
        <ProtectedRoute>
          <AppLayout />
        </ProtectedRoute>
      }>
        {/* Student */}
        <Route path="/dashboard" element={
          <ProtectedRoute requiredRole="student"><DashboardPage /></ProtectedRoute>
        } />
        <Route path="/chat" element={
          <ProtectedRoute requiredRole="student"><ChatPage /></ProtectedRoute>
        } />
        <Route path="/chat/:sessionId" element={
          <ProtectedRoute requiredRole="student"><ChatPage /></ProtectedRoute>
        } />
        <Route path="/profile" element={
          <ProtectedRoute requiredRole="student"><ProfilePage /></ProtectedRoute>
        } />

        {/* Admin */}
        <Route path="/admin" element={
          <ProtectedRoute requiredRole="admin"><AdminDashboardPage /></ProtectedRoute>
        } />
        {/* Admin test chat (both education officers and the supervisor): same
            workspace as the student chat, kept inside /admin so the student
            /chat route stays role-restricted. */}
        <Route path="/admin/chat" element={
          <ProtectedRoute requiredRole="admin">
            <ChatPage basePath="/admin/chat" adminMode />
          </ProtectedRoute>
        } />
        <Route path="/admin/chat/:sessionId" element={
          <ProtectedRoute requiredRole="admin">
            <ChatPage basePath="/admin/chat" adminMode />
          </ProtectedRoute>
        } />
        <Route path="/admin/calendar" element={
          <ProtectedRoute requiredRole="admin"><CalendarPage /></ProtectedRoute>
        } />
        {/* IA split (roadmap 0.3): calendar and documents are separate pages.
            The old combined URL keeps working through a redirect. */}
        <Route path="/admin/management" element={<Navigate to="/admin/calendar" replace />} />
        <Route path="/admin/documents" element={
          <ProtectedRoute requiredRole="admin"><DocumentsPage /></ProtectedRoute>
        } />
        <Route path="/admin/dataset" element={
          <ProtectedRoute requiredRole="admin"><DatasetPage /></ProtectedRoute>
        } />
        <Route path="/admin/prompts" element={
          <ProtectedRoute requiredRole="admin"><PromptsManagementPage /></ProtectedRoute>
        } />
        <Route path="/admin/announcements" element={
          <ProtectedRoute requiredRole="admin"><AnnouncementsManagementPage /></ProtectedRoute>
        } />
        <Route path="/admin/settings" element={
          <ProtectedRoute requiredRole="admin" requiresSuper><SettingsPage /></ProtectedRoute>
        } />
        <Route path="/admin/users" element={
          <ProtectedRoute requiredRole="admin"><UsersPage /></ProtectedRoute>
        } />
        <Route path="/admin/audit" element={
          <ProtectedRoute requiredRole="admin"><AuditLogPage /></ProtectedRoute>
        } />
        <Route path="/admin/profile" element={
          <ProtectedRoute requiredRole="admin"><AdminProfilePage /></ProtectedRoute>
        } />

        {/* Regulation Ingestion Wizard (Phase 14) */}
        <Route path="/officer/ingest" element={
          <ProtectedRoute requiredRole="admin"><IngestionIntroPage /></ProtectedRoute>
        } />
        <Route path="/officer/ingest/wizard" element={
          <ProtectedRoute requiredRole="admin"><IngestionWizardPage /></ProtectedRoute>
        } />
        <Route path="/officer/ingest/wizard/:jobId" element={
          <ProtectedRoute requiredRole="admin"><IngestionWizardPage /></ProtectedRoute>
        } />
        <Route path="/admin/ingest" element={
          <Navigate to="/officer/ingest" replace />
        } />
        <Route path="/admin/ingest/wizard" element={
          <Navigate to="/officer/ingest/wizard" replace />
        } />
      </Route>

      {/* Dev-only style guide (Phase 12.2): not linked from any nav */}
      <Route
        path="/dev/styleguide"
        element={
          <Suspense fallback={<div className="p-6 text-sm text-muted">در حال بارگذاری راهنمای سبک…</div>}>
            <StyleguidePage />
          </Suspense>
        }
      />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <ChatProvider>
          <AppRoutes />
        </ChatProvider>
      </AuthProvider>
    </BrowserRouter>
  )
}
