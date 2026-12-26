import React from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ThemeProvider } from './context/ThemeContext'
import { WorkspaceProvider } from './context/WorkspaceContext'
import { AppShell } from './layouts/AppShell'
import { LoginPage } from './pages/LoginPage'
import { OverviewPage } from './pages/OverviewPage'
import { GlobalTreasuryPage } from './pages/GlobalTreasuryPage'
import { LiquidityPage } from './pages/LiquidityPage'
import { FundingPage } from './pages/FundingPage'
import { FXPage } from './pages/FXPage'
import { ScenarioLabPage } from './pages/ScenarioLabPage'
import { AgentsPage } from './pages/AgentsPage'
import { CopilotPage } from './pages/CopilotPage'
import { AIInsightsPage } from './pages/AIInsightsPage'
import { CompliancePage } from './pages/CompliancePage'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { AuditTrailPage } from './pages/AuditTrailPage'
import { GovernancePage } from './pages/GovernancePage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'
import { DataIngestionPage } from './pages/DataIngestionPage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
})

const AppRoutes: React.FC = () => {
  const { isAuthenticated, loading } = useAuth()

  if (loading) {
    return (
      <div className="min-h-screen bg-canvas text-ink flex items-center justify-center">
        <div className="text-sm text-ink-muted animate-pulse">Loading TREZORA AI…</div>
      </div>
    )
  }

  if (!isAuthenticated) {
    return <LoginPage />
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/global-treasury" element={<GlobalTreasuryPage />} />
          <Route path="/liquidity" element={<LiquidityPage />} />
          <Route path="/funding" element={<FundingPage />} />
          <Route path="/fx" element={<FXPage />} />
          <Route path="/scenarios" element={<ScenarioLabPage />} />
          <Route path="/ai" element={<AIInsightsPage />} />
          <Route path="/agents" element={<AgentsPage />} />
          <Route path="/copilot" element={<CopilotPage />} />
          <Route path="/governance" element={<GovernancePage />} />
          <Route path="/compliance" element={<CompliancePage />} />
          <Route path="/approvals" element={<ApprovalsPage />} />
          <Route path="/audit" element={<AuditTrailPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/data-import" element={<DataIngestionPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <AuthProvider>
          <WorkspaceProvider>
            <AppRoutes />
          </WorkspaceProvider>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  )
}

export default App
