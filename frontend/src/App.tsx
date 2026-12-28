import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AuthProvider } from "./context/AuthContext";
import { AdvancedEvalPage } from "./pages/AdvancedEvalPage";
import { ComparisonDetailPage } from "./pages/ComparisonDetailPage";
import { ComparisonsPage } from "./pages/ComparisonsPage";
import { ConsistencyPage } from "./pages/ConsistencyPage";
import { DatasetDetailPage } from "./pages/DatasetDetailPage";
import { DatasetsPage } from "./pages/DatasetsPage";
import { DeveloperIntegrationsPage } from "./pages/DeveloperIntegrationsPage";
import { EvaluatorsPage } from "./pages/EvaluatorsPage";
import { LiveAnalyticsPage } from "./pages/LiveAnalyticsPage";
import { LoginPage } from "./pages/LoginPage";
import { MutationsPage } from "./pages/MutationsPage";
import { ProjectDetailPage } from "./pages/ProjectDetailPage";
import { ProjectOverviewPage } from "./pages/ProjectOverviewPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { RegisterPage } from "./pages/RegisterPage";
import { ReleasePoliciesPage } from "./pages/ReleasePoliciesPage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { RunsPage } from "./pages/RunsPage";
import { TargetDetailPage } from "./pages/TargetDetailPage";
import { TargetsPage } from "./pages/TargetsPage";

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<Navigate to="/projects" replace />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route element={<ProtectedRoute />}>
              <Route path="/projects" element={<ProjectsPage />} />
              <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
              <Route path="/projects/:projectId/overview" element={<ProjectOverviewPage />} />
              <Route path="/projects/:projectId/targets" element={<TargetsPage />} />
              <Route path="/projects/:projectId/targets/:targetId" element={<TargetDetailPage />} />
              <Route path="/projects/:projectId/datasets" element={<DatasetsPage />} />
              <Route path="/projects/:projectId/datasets/:datasetId" element={<DatasetDetailPage />} />
              <Route path="/projects/:projectId/evaluators" element={<EvaluatorsPage />} />
              <Route path="/projects/:projectId/runs" element={<RunsPage />} />
              <Route path="/projects/:projectId/runs/:runId" element={<RunDetailPage />} />
              <Route path="/projects/:projectId/comparisons" element={<ComparisonsPage />} />
              <Route
                path="/projects/:projectId/comparisons/:comparisonId"
                element={<ComparisonDetailPage />}
              />
              <Route path="/projects/:projectId/policies" element={<ReleasePoliciesPage />} />
              <Route path="/projects/:projectId/mutations" element={<MutationsPage />} />
              <Route path="/projects/:projectId/consistency" element={<ConsistencyPage />} />
              <Route path="/projects/:projectId/advanced-eval" element={<AdvancedEvalPage />} />
              <Route path="/projects/:projectId/analytics" element={<LiveAnalyticsPage />} />
              <Route path="/projects/:projectId/integrations" element={<DeveloperIntegrationsPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/projects" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
