import { Routes, Route, Navigate } from 'react-router-dom';
import { Layout } from './components/Layout';
import { ProtectedRoute } from './components/ProtectedRoute';
import { LoginPage } from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { ProjectDetailPage } from './pages/ProjectDetailPage';
import { BuildsListPage } from './pages/BuildsListPage';
import { BuildDetailPage } from './pages/BuildDetailPage';
import { WorkersListPage } from './pages/WorkersListPage';
import { ArtifactsListPage } from './pages/ArtifactsListPage';
import { ReleasesPage } from './pages/ReleasesPage';
import { SettingsPage } from './pages/SettingsPage';

function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/" element={<Layout />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="projects" element={<ProjectsPage />} />
          <Route path="projects/:projectId" element={<ProjectDetailPage />} />
          <Route path="projects/:projectId/releases" element={<ReleasesPage />} />
          <Route path="releases/:releaseId" element={<ReleasesPage />} />
          <Route path="builds" element={<BuildsListPage />} />
          <Route path="builds/:buildId" element={<BuildDetailPage />} />
          <Route path="workers" element={<WorkersListPage />} />
          <Route path="artifacts" element={<ArtifactsListPage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>
      </Route>
    </Routes>
  );
}

export default App;