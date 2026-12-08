import React, { Suspense, lazy, useEffect } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MotionConfig } from 'motion/react';
import { Layout } from './components/Layout';
import { ProtectedRoute } from './features/auth/ProtectedRoute';
import { ToastProvider } from './components/ui';
import { useAuthStore } from './stores/authStore';

const AnalyticsPage = lazy(() =>
  import('./features/analytics/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })),
);
const AssistantPage = lazy(() =>
  import('./features/assistant/AssistantPage').then((m) => ({ default: m.AssistantPage })),
);
const AuditLogsPage = lazy(() =>
  import('./features/management/AuditLogsPage').then((m) => ({ default: m.AuditLogsPage })),
);
const ComparisonPage = lazy(() =>
  import('./features/documents/ComparisonPage').then((m) => ({ default: m.ComparisonPage })),
);
const DashboardPage = lazy(() =>
  import('./features/dashboard/DashboardPage').then((m) => ({ default: m.DashboardPage })),
);
const DepartmentsPage = lazy(() =>
  import('./features/management/DepartmentsPage').then((m) => ({ default: m.DepartmentsPage })),
);
const DocumentDetailPage = lazy(() =>
  import('./features/documents/DocumentDetailPage').then((m) => ({ default: m.DocumentDetailPage })),
);
const DocumentsPage = lazy(() =>
  import('./features/documents/DocumentsPage').then((m) => ({ default: m.DocumentsPage })),
);
const KnowledgeGapsPage = lazy(() =>
  import('./features/gaps/KnowledgeGapsPage').then((m) => ({ default: m.KnowledgeGapsPage })),
);
const KnowledgeGraphPage = lazy(() =>
  import('./features/graph/KnowledgeGraphPage').then((m) => ({ default: m.KnowledgeGraphPage })),
);
const LoginPage = lazy(() =>
  import('./features/auth/LoginPage').then((m) => ({ default: m.LoginPage })),
);
const ProfilePage = lazy(() =>
  import('./features/management/ProfilePage').then((m) => ({ default: m.ProfilePage })),
);
const ReportsPage = lazy(() =>
  import('./features/reports/ReportsPage').then((m) => ({ default: m.ReportsPage })),
);
const SettingsPage = lazy(() =>
  import('./features/management/SettingsPage').then((m) => ({ default: m.SettingsPage })),
);
const UsersPage = lazy(() =>
  import('./features/management/UsersPage').then((m) => ({ default: m.UsersPage })),
);
const AgentWorkspacePage = lazy(() =>
  import('./features/agent-workspace/AgentWorkspacePage').then((m) => ({ default: m.AgentWorkspacePage })),
);
const KnowledgeStudioPage = lazy(() =>
  import('./features/knowledge-studio/KnowledgeStudioPage').then((m) => ({ default: m.KnowledgeStudioPage })),
);
const RagExplorerPage = lazy(() =>
  import('./features/rag-explorer/RagExplorerPage').then((m) => ({ default: m.RagExplorerPage })),
);
const AccessDeniedPage = lazy(() =>
  import('./features/misc/MiscPages').then((m) => ({ default: m.AccessDeniedPage })),
);
const NotFoundPage = lazy(() =>
  import('./features/misc/MiscPages').then((m) => ({ default: m.NotFoundPage })),
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

function RouteFallback() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center" role="status" aria-label="Loading">
      <div className="flex flex-col items-center gap-3 text-[var(--ink-3)]">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-[var(--line)] border-t-[var(--accent)]" />
        <span className="text-xs">Loading workspace…</span>
      </div>
    </div>
  );
}

export function App() {
  const theme = useAuthStore((state) => state.theme);

  useEffect(() => {
    if (theme !== 'system') return;
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => useAuthStore.getState().setTheme('system');
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  }, [theme]);

  return (
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <BrowserRouter>
            <Suspense fallback={<RouteFallback />}>
              <Routes>
                <Route path="/login" element={<LoginPage />} />
                <Route element={<ProtectedRoute />}>
                  <Route element={<Layout />}>
                    <Route path="/" element={<DashboardPage />} />
                    <Route path="/assistant" element={<AssistantPage />} />
                    <Route path="/agents" element={<AgentWorkspacePage />} />
                    <Route path="/documents" element={<DocumentsPage />} />
                    <Route path="/documents/:id" element={<DocumentDetailPage />} />
                    <Route path="/knowledge-studio" element={<KnowledgeStudioPage />} />
                    <Route path="/knowledge-graph" element={<KnowledgeGraphPage />} />
                    <Route path="/knowledge-gaps" element={<KnowledgeGapsPage />} />
                    <Route path="/compare" element={<ComparisonPage />} />
                    <Route path="/reports" element={<ReportsPage />} />
                    <Route path="/analytics" element={<AnalyticsPage />} />
                    <Route path="/rag-explorer" element={<RagExplorerPage />} />
                    <Route path="/profile" element={<ProfilePage />} />
                    <Route path="/settings" element={<SettingsPage />} />
                    <Route path="/access-denied" element={<AccessDeniedPage />} />

                    <Route element={<ProtectedRoute allowedRoles={['super_admin']} />}>
                      <Route path="/audit" element={<AuditLogsPage />} />
                    </Route>

                    <Route element={<ProtectedRoute allowedRoles={['super_admin', 'department_admin']} />}>
                      <Route path="/users" element={<UsersPage />} />
                      <Route path="/departments" element={<DepartmentsPage />} />
                    </Route>

                    <Route path="*" element={<NotFoundPage />} />
                  </Route>
                </Route>
              </Routes>
            </Suspense>
          </BrowserRouter>
        </ToastProvider>
      </QueryClientProvider>
    </MotionConfig>
  );
}

export default App;
