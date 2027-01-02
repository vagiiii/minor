import { MotionConfig } from 'framer-motion';
import { Navigate, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from './components/ProtectedRoute';
import { LoginPage } from './pages/LoginPage';
import { CasesPage } from './pages/CasesPage';
import { CaseDashboardPage } from './pages/CaseDashboardPage';
import { EvidenceDetailPage } from './pages/EvidenceDetailPage';
import { HistoricalIntelPage } from './pages/HistoricalIntelPage';
import { AdminPage } from './pages/AdminPage';

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/cases"
          element={
            <ProtectedRoute>
              <CasesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/cases/:caseId"
          element={
            <ProtectedRoute>
              <CaseDashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/evidence/:evidenceId"
          element={
            <ProtectedRoute>
              <EvidenceDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/historical"
          element={
            <ProtectedRoute>
              <HistoricalIntelPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin"
          element={
            <ProtectedRoute roles={['admin']}>
              <AdminPage />
            </ProtectedRoute>
          }
        />
        <Route path="/" element={<Navigate to="/cases" replace />} />
        <Route path="*" element={<Navigate to="/cases" replace />} />
      </Routes>
    </MotionConfig>
  );
}
