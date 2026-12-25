import React, { useMemo, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Bell,
  Bot,
  Building2,
  CheckSquare,
  ChevronDown,
  ChevronRight,
  Coins,
  Compass,
  FileBarChart2,
  Globe2,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Sun,
  X,
} from 'lucide-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { TrezoraLogo } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { api } from '../services/api'

interface NavItem {
  to: string
  label: string
  icon: React.ComponentType<{ className?: string }>
  end?: boolean
  badgeKey?: 'risk' | 'approvals'
}

interface NavGroup {
  id: string
  label: string
  items: NavItem[]
}

const NAV_GROUPS: NavGroup[] = [
  {
    id: 'workspace',
    label: 'Workspace',
    items: [{ to: '/', label: 'Overview', icon: LayoutDashboard, end: true }],
  },
  {
    id: 'operations',
    label: 'Treasury Operations',
    items: [
      { to: '/liquidity', label: 'Cash & Liquidity', icon: Activity, badgeKey: 'risk' },
      { to: '/global-treasury', label: 'Entities & Accounts', icon: Building2 },
    ],
  },
  {
    id: 'financial',
    label: 'Financial Management',
    items: [
      { to: '/funding', label: 'Funding & Debt', icon: Coins },
      { to: '/fx', label: 'FX & Risk', icon: Globe2 },
      { to: '/scenarios', label: 'Scenario Planning', icon: SlidersHorizontal },
    ],
  },
  {
    id: 'intelligence',
    label: 'Intelligence',
    items: [{ to: '/ai', label: 'AI & Insights', icon: Bot }],
  },
  {
    id: 'governance',
    label: 'Control & Governance',
    items: [
      { to: '/approvals', label: 'Approvals', icon: CheckSquare, badgeKey: 'approvals' },
      { to: '/governance', label: 'Compliance & Audit', icon: ShieldCheck },
    ],
  },
  {
    id: 'reporting',
    label: 'Reporting',
    items: [{ to: '/reports', label: 'Reports', icon: FileBarChart2 }],
  },
  {
    id: 'admin',
    label: 'Administration',
    items: [{ to: '/settings', label: 'Administration', icon: Settings }],
  },
]

const ROUTE_META: Record<string, { section: string; label: string }> = {
  '/': { section: 'Workspace', label: 'Overview' },
  '/liquidity': { section: 'Treasury Operations', label: 'Cash & Liquidity' },
  '/global-treasury': { section: 'Treasury Operations', label: 'Entities & Accounts' },
  '/funding': { section: 'Financial Management', label: 'Funding & Debt' },
  '/fx': { section: 'Financial Management', label: 'FX & Risk' },
  '/scenarios': { section: 'Financial Management', label: 'Scenario Planning' },
  '/ai': { section: 'Intelligence', label: 'AI & Insights' },
  '/agents': { section: 'Intelligence', label: 'Agent Monitor' },
  '/copilot': { section: 'Intelligence', label: 'AI Copilot' },
  '/approvals': { section: 'Control & Governance', label: 'Approvals' },
  '/governance': { section: 'Control & Governance', label: 'Compliance & Audit' },
  '/compliance': { section: 'Control & Governance', label: 'Compliance' },
  '/audit': { section: 'Control & Governance', label: 'Audit Trail' },
  '/reports': { section: 'Reporting', label: 'Reports' },
  '/settings': { section: 'Administration', label: 'Administration' },
}

const WORKFLOW_GUIDE: Record<
  string,
  { step: number; title: string; insight: string; prev?: { to: string; label: string }; next?: { to: string; label: string } }
> = {
  '/': {
    step: 0,
    title: 'Executive Overview',
    insight: 'Start here: a group holding $26M global cash (+$3M surplus) can still face a $3.5M subsidiary shortfall.',
    next: { to: '/liquidity', label: 'Step 1: Cash & Liquidity' },
  },
  '/liquidity': {
    step: 1,
    title: 'Cash Investigation',
    insight: 'Deterministic Python Decimal engine flags the exact subsidiary liquidity gap — zero LLM math.',
    prev: { to: '/', label: 'Overview' },
    next: { to: '/global-treasury', label: 'Step 2: Entities & Accounts' },
  },
  '/global-treasury': {
    step: 2,
    title: 'Consolidated Cash Visibility',
    insight: 'Exposes idle surplus sitting across other entities while one subsidiary runs short.',
    prev: { to: '/liquidity', label: 'Cash & Liquidity' },
    next: { to: '/funding', label: 'Step 3: Funding & Debt' },
  },
  '/funding': {
    step: 3,
    title: 'Funding Optimization (OR-Tools)',
    insight: 'Constraint solver picks the lowest-cost intercompany / credit funding plan.',
    prev: { to: '/global-treasury', label: 'Entities & Accounts' },
    next: { to: '/fx', label: 'Step 4: FX & Risk' },
  },
  '/fx': {
    step: 4,
    title: 'FX Exposure & Risk',
    insight: 'Quantifies currency exposure and hedge sensitivity before committing cross-border funds.',
    prev: { to: '/funding', label: 'Funding & Debt' },
    next: { to: '/ai', label: 'Step 5: AI & Insights' },
  },
  '/scenarios': {
    step: 4,
    title: 'Scenario Simulation',
    insight: 'Stress-test macro and FX shocks deterministically before recommending action.',
    prev: { to: '/fx', label: 'FX & Risk' },
    next: { to: '/ai', label: 'Step 5: AI & Insights' },
  },
  '/ai': {
    step: 5,
    title: 'AI & Insights (9-Agent Execution)',
    insight: 'Every agent calls real backend tools and separates verified calculations from AI recommendations.',
    prev: { to: '/fx', label: 'FX & Risk' },
    next: { to: '/approvals', label: 'Step 6: Approvals' },
  },
  '/agents': {
    step: 5,
    title: 'Agent Monitor',
    insight: 'Live trace of 9 LangGraph agents executing real Python financial tools.',
    prev: { to: '/fx', label: 'FX & Risk' },
    next: { to: '/approvals', label: 'Step 6: Approvals' },
  },
  '/copilot': {
    step: 5,
    title: 'AI Copilot',
    insight: 'Grounded strictly in deterministic backend data — never hallucinated numbers.',
    prev: { to: '/ai', label: 'AI & Insights' },
    next: { to: '/approvals', label: 'Step 6: Approvals' },
  },
  '/approvals': {
    step: 6,
    title: 'Human Approval Gate (RBAC)',
    insight: 'Zero autonomous fund transfers: only authorized approver roles can sign off.',
    prev: { to: '/ai', label: 'AI & Insights' },
    next: { to: '/governance', label: 'Compliance & Audit' },
  },
  '/governance': {
    step: 6,
    title: 'Compliance & Audit Record',
    insight: 'Policy validation and append-only audit trail for every decision and simulation.',
    prev: { to: '/approvals', label: 'Approvals' },
    next: { to: '/reports', label: 'Reports' },
  },
}

const ALL_SEARCH_ITEMS = NAV_GROUPS.flatMap((g) =>
  g.items.map((item) => ({ ...item, group: g.label }))
)

export const AppShell: React.FC = () => {
  const { user, logout } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const {
    entityCode,
    setEntityCode,
    reportingCurrency,
    setReportingCurrency,
    aiDrawerOpen,
    setAiDrawerOpen,
  } = useWorkspace()

  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({})
  const [searchOpen, setSearchOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [notifOpen, setNotifOpen] = useState(false)
  const [resetting, setResetting] = useState(false)

  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()

  const healthQ = useQuery({
    queryKey: ['health'],
    queryFn: async () => (await api.get('/health')).data,
    staleTime: 60_000,
  })
  const badgeQ = useQuery({
    queryKey: ['shell-badges'],
    queryFn: async () => (await api.get('/treasury/dashboard', { params: { horizon_days: 30 } })).data,
    staleTime: 20_000,
  })

  const pendingApprovals = badgeQ.data?.pending_approvals_count || 0
  const entitiesAtRisk = badgeQ.data?.entities_at_risk || []
  const riskCount = entitiesAtRisk.length
  const totalNotifs = pendingApprovals + riskCount
  const entities = badgeQ.data?.cash_by_entity || []

  const routeMeta = ROUTE_META[location.pathname] || { section: 'Workspace', label: 'Overview' }
  const currentStep = WORKFLOW_GUIDE[location.pathname]

  const filteredSearch = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return ALL_SEARCH_ITEMS
    return ALL_SEARCH_ITEMS.filter(
      (i) => i.label.toLowerCase().includes(q) || i.group.toLowerCase().includes(q)
    )
  }, [searchQuery])

  const toggleGroup = (id: string) =>
    setCollapsedGroups((prev) => ({ ...prev, [id]: !prev[id] }))

  const handleResetDemo = async () => {
    if (!window.confirm('Reset all demonstration data back to deterministic baseline fixtures?')) return
    setResetting(true)
    try {
      await api.post('/demo/reset')
      await queryClient.invalidateQueries()
    } finally {
      setResetting(false)
    }
  }

  return (
    <div className="min-h-screen relative overflow-x-clip flex bg-canvas text-ink">
      {/* Shared Layered Institutional Mesh Gradient + Subtle Grid Background */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 -z-0 overflow-hidden"
      >
        <div
          className="absolute -top-32 -left-32 w-[520px] h-[520px] rounded-full blur-3xl opacity-30 dark:opacity-20"
          style={{ background: 'radial-gradient(circle, #3b82f6 0%, transparent 70%)' }}
        />
        <div
          className="absolute top-1/4 -right-32 w-[540px] h-[540px] rounded-full blur-3xl opacity-25 dark:opacity-15"
          style={{ background: 'radial-gradient(circle, #14b8a6 0%, transparent 70%)' }}
        />
        <div
          className="absolute -bottom-40 left-1/3 w-[560px] h-[560px] rounded-full blur-3xl opacity-20 dark:opacity-15"
          style={{ background: 'radial-gradient(circle, #6366f1 0%, transparent 70%)' }}
        />
        <div
          className="absolute inset-0 opacity-[0.035] dark:opacity-[0.06]"
          style={{
            backgroundImage:
              'linear-gradient(to right, currentColor 1px, transparent 1px), linear-gradient(to bottom, currentColor 1px, transparent 1px)',
            backgroundSize: '40px 40px',
          }}
        />
      </div>

      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-30 lg:hidden no-print"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Persistent Enterprise Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-64 bg-surface/90 backdrop-blur-xl border-r border-line flex flex-col transition-transform duration-200 no-print ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="h-14 px-4 flex items-center justify-between border-b border-line">
          <button onClick={() => navigate('/')} className="flex items-center gap-2.5 text-left">
            <TrezoraLogo size={28} />
            <div>
              <div className="text-sm font-bold tracking-wider text-ink leading-none">TREZORA AI</div>
              <div className="text-[10px] text-brand mt-0.5 tracking-tight font-medium">Treasury Operating System</div>
            </div>
          </button>
          <button className="lg:hidden text-ink-muted hover:text-ink" onClick={() => setSidebarOpen(false)}>
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-3">
          {NAV_GROUPS.map((group) => {
            const isCollapsed = Boolean(collapsedGroups[group.id])
            return (
              <div key={group.id}>
                <button
                  type="button"
                  onClick={() => toggleGroup(group.id)}
                  className="w-full flex items-center justify-between px-2.5 mb-1 text-[10px] font-bold uppercase tracking-widest text-ink-muted hover:text-ink transition-colors"
                >
                  <span>{group.label}</span>
                  <ChevronDown
                    className={`w-3 h-3 transition-transform ${isCollapsed ? '-rotate-90' : ''}`}
                  />
                </button>
                {!isCollapsed && (
                  <div className="space-y-0.5">
                    {group.items.map(({ to, label, icon: Icon, end, badgeKey }) => (
                      <NavLink
                        key={to}
                        to={to}
                        end={end}
                        onClick={() => setSidebarOpen(false)}
                        className={({ isActive }) =>
                          `flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-[13px] font-medium transition-colors ${
                            isActive
                              ? 'bg-brand-soft text-brand border border-brand/25'
                              : 'text-ink-muted hover:text-ink hover:bg-surface-2 border border-transparent'
                          }`
                        }
                      >
                        <span className="flex items-center gap-2.5 min-w-0">
                          <Icon className="w-4 h-4 shrink-0" />
                          <span className="truncate">{label}</span>
                        </span>
                        {badgeKey === 'approvals' && pendingApprovals > 0 && (
                          <span className="px-1.5 py-0.5 rounded-full bg-amber-500/20 text-amber-700 dark:text-amber-300 text-[10px] font-mono leading-none">
                            {pendingApprovals}
                          </span>
                        )}
                        {badgeKey === 'risk' && riskCount > 0 && (
                          <span
                            className="w-2 h-2 rounded-full bg-rose-500 shrink-0"
                            title={`${riskCount} entity at risk`}
                          />
                        )}
                      </NavLink>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </nav>

        <div className="p-3 border-t border-line space-y-2">
          <button
            onClick={handleResetDemo}
            disabled={resetting}
            className="w-full flex items-center justify-center gap-2 px-3 py-1.5 rounded-lg bg-surface-2 hover:bg-navy-750 border border-line text-xs font-medium text-ink transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${resetting ? 'animate-spin' : ''}`} />
            {resetting ? 'Resetting...' : 'Reset Demo Data'}
          </button>
          <div className="text-[10px] text-ink-muted text-center">
            Simulation only • No live transfers
          </div>
        </div>
      </aside>

      {/* Main Column */}
      <div className="relative z-10 flex-1 flex flex-col min-w-0">
        {/* Global Top Navigation Bar */}
        <header className="h-14 bg-surface/95 backdrop-blur border-b border-line px-4 lg:px-6 flex items-center justify-between gap-3 sticky top-0 z-20 no-print">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              className="lg:hidden text-ink-muted hover:text-ink"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu className="w-5 h-5" />
            </button>

            {/* Entity Selector */}
            <select
              value={entityCode}
              onChange={(e) => setEntityCode(e.target.value)}
              aria-label="Select entity context"
              className="hidden sm:block bg-surface-2 border border-line rounded-lg px-2.5 py-1.5 text-xs font-medium text-ink focus:outline-none focus:border-brand"
            >
              <option value="">Aurelia Group (All)</option>
              {entities.map((e: any) => (
                <option key={e.code} value={e.code}>
                  {e.code} — {e.name}
                </option>
              ))}
            </select>

            {/* Reporting Currency Selector */}
            <select
              value={reportingCurrency}
              onChange={(e) => setReportingCurrency(e.target.value)}
              aria-label="Reporting currency"
              className="hidden md:block bg-surface-2 border border-line rounded-lg px-2 py-1.5 text-xs font-mono font-medium text-ink focus:outline-none focus:border-brand"
            >
              {['USD', 'EUR', 'GBP', 'INR', 'SGD'].map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            {/* Reporting Date */}
            <span className="hidden xl:inline text-xs font-mono text-ink-muted px-2 py-1 rounded bg-surface-2 border border-line">
              As of {healthQ.data?.base_date || '2026-04-01'}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {/* Global Search Trigger */}
            <button
              onClick={() => setSearchOpen(true)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-line bg-surface-2 hover:bg-navy-750 text-xs text-ink-muted transition-colors"
              title="Search modules"
            >
              <Search className="w-3.5 h-3.5" />
              <span className="hidden md:inline">Search</span>
            </button>

            {/* Contextual AI Assistant Trigger */}
            <button
              onClick={() => setAiDrawerOpen(true)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-brand/30 bg-brand-soft hover:border-brand/60 text-xs font-semibold text-brand transition-colors"
              title="Open Contextual AI Assistant"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">AI Assist</span>
            </button>

            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                className="relative p-1.5 rounded-lg border border-line bg-surface-2 hover:bg-navy-750 text-ink-muted hover:text-ink transition-colors"
                aria-label="Notifications"
              >
                <Bell className="w-4 h-4" />
                {totalNotifs > 0 && (
                  <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-rose-500 text-white text-[9px] font-bold flex items-center justify-center">
                    {totalNotifs}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-72 rounded-xl border border-line bg-surface shadow-lg p-3 z-50 space-y-2">
                  <div className="flex items-center justify-between text-xs font-semibold text-ink">
                    <span>Treasury Alerts</span>
                    <button onClick={() => setNotifOpen(false)} className="text-ink-muted hover:text-ink">
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {entitiesAtRisk.map((e: any) => (
                    <button
                      key={e.code}
                      onClick={() => {
                        setNotifOpen(false)
                        navigate(`/liquidity?entity=${e.code}`)
                      }}
                      className="w-full text-left p-2 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs hover:border-rose-500/50 transition-colors"
                    >
                      <div className="font-semibold text-rose-600 dark:text-rose-300">
                        {e.code} reserve breach on Day {e.first_breach_day}
                      </div>
                      <div className="text-[11px] text-ink-muted">Click to investigate liquidity gap</div>
                    </button>
                  ))}
                  {pendingApprovals > 0 && (
                    <button
                      onClick={() => {
                        setNotifOpen(false)
                        navigate('/approvals')
                      }}
                      className="w-full text-left p-2 rounded-lg bg-amber-500/10 border border-amber-500/25 text-xs hover:border-amber-500/50 transition-colors"
                    >
                      <div className="font-semibold text-amber-700 dark:text-amber-300">
                        {pendingApprovals} pending approval{pendingApprovals > 1 ? 's' : ''}
                      </div>
                      <div className="text-[11px] text-ink-muted">Human sign-off required</div>
                    </button>
                  )}
                  {totalNotifs === 0 && (
                    <div className="text-xs text-ink-muted py-3 text-center">No active alerts.</div>
                  )}
                </div>
              )}
            </div>

            {/* Theme Toggle */}
            <button
              onClick={toggleTheme}
              title={theme === 'light' ? 'Switch to Dark Mode' : 'Switch to Light Mode'}
              className="p-1.5 rounded-lg border border-line bg-surface-2 hover:bg-navy-750 text-ink-muted hover:text-ink transition-colors"
              aria-label="Toggle theme"
            >
              {theme === 'light' ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
            </button>

            {/* User Profile + Sign Out */}
            {user && (
              <div className="flex items-center gap-2 pl-2 border-l border-line">
                <div className="hidden lg:block text-right leading-tight">
                  <div className="text-xs font-semibold text-ink">{user.full_name}</div>
                  <div className="text-[10px] text-ink-muted uppercase tracking-wide">
                    {user.role.replace('_', ' ')}
                  </div>
                </div>
                <button
                  onClick={logout}
                  title="Sign out"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-line bg-surface-2 hover:bg-rose-500/15 hover:border-rose-500/40 hover:text-rose-600 dark:hover:text-rose-300 text-xs font-medium text-ink transition-colors"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Sign out</span>
                </button>
              </div>
            )}
          </div>
        </header>

        {/* Main Content with Breadcrumbs */}
        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto flex flex-col gap-5">
          {/* Breadcrumb Trail */}
          <div className="no-print flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
            <div className="flex items-center gap-1.5">
              <span>{routeMeta.section}</span>
              <ChevronRight className="w-3.5 h-3.5" />
              <span className="font-semibold text-ink">{routeMeta.label}</span>
              {entityCode && (
                <>
                  <ChevronRight className="w-3.5 h-3.5" />
                  <span className="px-1.5 py-0.5 rounded bg-brand-soft text-brand font-mono text-[10px]">
                    {entityCode}
                  </span>
                </>
              )}
            </div>
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-amber-500/10 border border-amber-500/30 text-[10px] font-semibold uppercase tracking-wider text-amber-700 dark:text-amber-300">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
              Synthetic Demo Environment
            </span>
          </div>

          <div className="flex-1">
            <Outlet />
          </div>

          {/* Connected Workflow / Judge Guide Bar */}
          {currentStep && (
            <div className="no-print rounded-xl border border-line bg-surface px-4 py-3 shadow-card flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-start gap-2.5 min-w-0">
                <div className="p-1.5 rounded-lg bg-brand-soft text-brand shrink-0 mt-0.5">
                  <Compass className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-brand-soft text-brand-ink">
                      {currentStep.step === 0
                        ? 'Workflow Guide • Start'
                        : `Workflow Step ${currentStep.step} of 6`}
                    </span>
                    <span className="text-xs font-semibold text-ink">{currentStep.title}</span>
                  </div>
                  <p className="text-xs text-ink-muted mt-0.5">{currentStep.insight}</p>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {currentStep.prev && (
                  <button
                    onClick={() => navigate(currentStep.prev!.to)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-line bg-surface-2 hover:bg-navy-750 text-xs font-medium text-ink transition-colors"
                  >
                    <ArrowLeft className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">{currentStep.prev.label}</span>
                  </button>
                )}
                {currentStep.next && (
                  <button
                    onClick={() => navigate(currentStep.next!.to)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-brand hover:bg-brand-hover text-xs font-semibold text-white transition-colors"
                  >
                    <span>{currentStep.next.label}</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          )}
        </main>
      </div>

      {/* Global Search Modal */}
      {searchOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-start justify-center pt-20 p-4"
          onClick={() => setSearchOpen(false)}
        >
          <div
            className="w-full max-w-md rounded-2xl border border-line bg-surface shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2 px-4 py-3 border-b border-line">
              <Search className="w-4 h-4 text-ink-muted" />
              <input
                autoFocus
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Jump to module..."
                className="flex-1 bg-transparent text-sm text-ink focus:outline-none"
              />
              <button onClick={() => setSearchOpen(false)} className="text-ink-muted hover:text-ink">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="max-h-72 overflow-y-auto p-2 space-y-1">
              {filteredSearch.map((item) => (
                <button
                  key={item.to}
                  onClick={() => {
                    navigate(item.to)
                    setSearchOpen(false)
                    setSearchQuery('')
                  }}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-lg hover:bg-surface-2 text-left text-xs transition-colors"
                >
                  <span className="flex items-center gap-2.5 font-medium text-ink">
                    <item.icon className="w-4 h-4 text-brand" />
                    {item.label}
                  </span>
                  <span className="text-[10px] text-ink-muted">{item.group}</span>
                </button>
              ))}
              {filteredSearch.length === 0 && (
                <div className="py-6 text-center text-xs text-ink-muted">No matching modules.</div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Contextual AI Assistant Drawer */}
      {aiDrawerOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/35 flex justify-end"
          onClick={() => setAiDrawerOpen(false)}
        >
          <div
            className="w-full max-w-sm bg-surface border-l border-line shadow-2xl flex flex-col h-full"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="h-14 px-4 border-b border-line flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-bold text-ink">
                <Sparkles className="w-4 h-4 text-brand" />
                Contextual AI Assistant
              </div>
              <button onClick={() => setAiDrawerOpen(false)} className="text-ink-muted hover:text-ink">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="flex-1 p-4 space-y-4 overflow-y-auto text-xs">
              <div className="p-3 rounded-xl bg-surface-2 border border-line">
                <div className="text-[10px] font-bold uppercase tracking-wider text-ink-muted mb-1">
                  Active Context
                </div>
                <div className="font-semibold text-ink">
                  {routeMeta.section} → {routeMeta.label}
                </div>
                <div className="text-ink-muted mt-0.5">
                  Entity: <strong className="text-ink">{entityCode || 'Group (All)'}</strong> • Currency:{' '}
                  <strong className="text-ink">{reportingCurrency}</strong>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/25 text-amber-800 dark:text-amber-200 leading-relaxed">
                <strong>AI Separation Notice:</strong> Recommendations are generated by the 9-agent LangGraph layer and verified against deterministic Python calculations before human approval.
              </div>

              <div className="space-y-2">
                <div className="text-[10px] font-bold uppercase tracking-wider text-ink-muted">
                  Quick Actions
                </div>
                <button
                  onClick={() => {
                    setAiDrawerOpen(false)
                    navigate('/ai')
                  }}
                  className="w-full text-left p-3 rounded-xl border border-line bg-surface-2 hover:border-brand/50 transition-colors"
                >
                  <div className="font-semibold text-ink flex items-center gap-2">
                    <Bot className="w-4 h-4 text-brand" />
                    Open Agent Monitor
                  </div>
                  <div className="text-[11px] text-ink-muted mt-0.5">
                    Run the 9-agent investigation with real backend tools.
                  </div>
                </button>
                <button
                  onClick={() => {
                    setAiDrawerOpen(false)
                    navigate('/copilot')
                  }}
                  className="w-full text-left p-3 rounded-xl border border-line bg-surface-2 hover:border-brand/50 transition-colors"
                >
                  <div className="font-semibold text-ink flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-brand" />
                    Ask AI Copilot
                  </div>
                  <div className="text-[11px] text-ink-muted mt-0.5">
                    Query cash forecasts, FX risk, and funding options.
                  </div>
                </button>
                <button
                  onClick={() => {
                    setAiDrawerOpen(false)
                    navigate('/approvals')
                  }}
                  className="w-full text-left p-3 rounded-xl border border-line bg-surface-2 hover:border-brand/50 transition-colors"
                >
                  <div className="font-semibold text-ink flex items-center gap-2">
                    <CheckSquare className="w-4 h-4 text-brand" />
                    Review Pending Approvals ({pendingApprovals})
                  </div>
                  <div className="text-[11px] text-ink-muted mt-0.5">
                    Enforce role-based human sign-off.
                  </div>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
