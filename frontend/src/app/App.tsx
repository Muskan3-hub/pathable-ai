import { Navigate, Route, Routes } from 'react-router-dom';
import { DashboardPage } from '../features/dashboard/DashboardPage';
import { LoginPage } from '../features/auth/LoginPage';
import { RegisterPage } from '../features/auth/RegisterPage';
import { RequireAuth } from '../features/auth/RequireAuth';
import { AccessibilityDashboardPage } from '../features/accessibility/AccessibilityDashboardPage';
import { MapPage } from '../features/map/MapPage';
import { RoutePlanningPage } from '../features/routes/RoutePlanningPage';
import { ProfilePage } from '../features/profile/ProfilePage';
import { MyReportsPage } from '../features/reports/MyReportsPage';
import { AdminDashboardPage } from '../features/admin/AdminDashboardPage';
import { ReportDetailsPage } from '../features/reports/ReportDetailsPage';
import { ReportFormPage } from '../features/reports/ReportFormPage';
import { AppLayout } from './layout/AppLayout';

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="/map" element={<MapPage />} />
          <Route path="/routes" element={<RoutePlanningPage />} />
          <Route path="/accessibility" element={<AccessibilityDashboardPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/reports/new" element={<ReportFormPage />} />
          <Route path="/reports/mine" element={<MyReportsPage />} />
          <Route path="/reports/:reportId" element={<ReportDetailsPage />} />
          <Route path="/admin" element={<AdminDashboardPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
