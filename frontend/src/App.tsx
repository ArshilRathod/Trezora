import React, { useState } from 'react'
import { BrowserRouter, Route, Routes, useNavigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ThemeProvider } from './context/ThemeContext'
import { WorkspaceProvider } from './context/WorkspaceContext'
import { AppShell } from './layouts/AppShell'
import { LandingPage } from './pages/LandingPage'
import { GuidedExperiencePage } from './pages/GuidedExperiencePage'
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
import { IntelligencePage } from './pages/IntelligencePage'
import { CompliancePage } from './pages/CompliancePage'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { AuditTrailPage } from './pages/AuditTrailPage'
import { GovernancePage } from './pages/GovernancePage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'
import { DataIngestionPage } from './pages/DataIngestionPage'
import { ArchitecturePage } from './pages/ArchitecturePage'
import { ImpactPage } from './pages/ImpactPage'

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
  const navigate = useNavigate()
  const [showLogin, setShowLogin] = useState(false)

  if (loading) {
    return (
      <div className="min-h-screen bg-canvas text-ink flex items-center justify-center">
        <div className="text-sm text-ink-muted animate-pulse">Loading TREZORA AI…</div>
      </div>
    )
  }

  return (
    <Routes>
      <Route
        path="/explore/guided"
        element={
          <GuidedExperiencePage
            onExitHome={() => {
              setShowLogin(false)
              navigate('/')
            }}
            onOpenWorkspace={() => {
              setShowLogin(true)
              navigate('/')
            }}
          />
        }
      />
      {!isAuthenticated ? (
        <Route
          path="*"
          element={
            showLogin ? (
              <LoginPage />
            ) : (
              <LandingPage
                onEnterApp={() => setShowLogin(true)}
                onStartGuided={() => navigate('/explore/guided')}
              />
            )
          }
        />
      ) : (
        <Route element={<AppShell />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/global-treasury" element={<GlobalTreasuryPage />} />
          <Route path="/liquidity" element={<LiquidityPage />} />
          <Route path="/funding" element={<FundingPage />} />
          <Route path="/fx" element={<FXPage />} />
          <Route path="/scenarios" element={<ScenarioLabPage />} />
          <Route path="/intelligence" element={<IntelligencePage />} />
          <Route path="/ai" element={<AIInsightsPage />} />
          <Route path="/agents" element={<AgentsPage />} />
          <Route path="/copilot" element={<CopilotPage />} />
          <Route path="/governance" element={<GovernancePage />} />
          <Route path="/compliance" element={<CompliancePage />} />
          <Route path="/approvals" element={<ApprovalsPage />} />
          <Route path="/audit" element={<AuditTrailPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/data-import" element={<DataIngestionPage />} />
          <Route path="/architecture" element={<ArchitecturePage />} />
          <Route path="/impact" element={<ImpactPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      )}
    </Routes>
  )
}

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <AuthProvider>
          <WorkspaceProvider>
            <BrowserRouter>
              <AppRoutes />
            </BrowserRouter>
          </WorkspaceProvider>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  )
}

export default App
