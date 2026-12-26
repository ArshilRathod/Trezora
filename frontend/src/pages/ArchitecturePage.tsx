import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  ArrowDown,
  ArrowRight,
  Bot,
  CheckCircle2,
  Cpu,
  Database,
  Layers,
  Lock,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react'

type ArchTab = 'overview' | 'pipeline' | 'ai' | 'engines' | 'governance'

interface SystemNode {
  id: string
  title: string
  layer: string
  role: string
  inputs: string
  outputs: string
  connectsTo: string[]
  route?: string
  routeLabel?: string
}

const SYSTEM_NODES: SystemNode[] = [
  {
    id: 'frontend',
    title: 'React + TypeScript Workspace',
    layer: 'Frontend Application (Vite)',
    role: 'Renders the landing page, guided walkthrough, Intelligence Command Center, Scenario Lab, and treasury workspace.',
    inputs: 'User actions, query parameters, JWT bearer token.',
    outputs: 'API requests to FastAPI and interactive Recharts visualizations.',
    connectsTo: ['api'],
    route: '/',
    routeLabel: 'Open Overview',
  },
  {
    id: 'api',
    title: 'FastAPI REST & SSE Layer',
    layer: 'Backend API Layer',
    role: 'Validates requests via Pydantic v2, enforces RBAC/JWT dependencies, and streams real-time SSE agent events.',
    inputs: 'HTTP JSON requests & Authorization headers from frontend.',
    outputs: 'Structured JSON responses, CSV exports, and SSE event streams.',
    connectsTo: ['frontend', 'orchestrator', 'engines', 'db'],
  },
  {
    id: 'orchestrator',
    title: 'LangGraph AI Orchestrator',
    layer: 'AI & Orchestration Service',
    role: 'Coordinates multi-agent treasury investigations, invokes deterministic backend tools, and summarizes results (with deterministic fallback if Ollama is offline).',
    inputs: 'User query, entity code, forecast horizon, optional source limit overrides.',
    outputs: 'Agent run logs, tool execution traces, and executive summary.',
    connectsTo: ['api', 'engines', 'verification'],
    route: '/intelligence',
    routeLabel: 'Open Intelligence',
  },
  {
    id: 'engines',
    title: 'Deterministic Financial & OR-Tools Engines',
    layer: 'Core Computation Layer',
    role: 'Executes Python Decimal cash forecasting, FX stress tests, scenario comparisons, and Google OR-Tools CBC funding optimization.',
    inputs: 'Entity balances, cash flows, reserve thresholds, rates, transfer limits.',
    outputs: 'Reproducible projections, optimal allocations, and cost savings.',
    connectsTo: ['api', 'orchestrator', 'verification', 'db'],
    route: '/funding',
    routeLabel: 'Open Funding Optimizer',
  },
  {
    id: 'verification',
    title: 'Verification & Policy Engine',
    layer: 'Governance & Audit Layer',
    role: 'Independently recalculates funding totals, validates lending limits and reserves, checks internal treasury policies, and logs audit records.',
    inputs: 'Proposed allocation plan, entity reserves, policy JSON rules.',
    outputs: 'PASS/FAIL check breakdown, policy flags, and append-only audit rows.',
    connectsTo: ['orchestrator', 'engines', 'db'],
    route: '/governance',
    routeLabel: 'Open Compliance & Audit',
  },
  {
    id: 'db',
    title: 'SQLAlchemy Database',
    layer: 'Persistence Layer',
    role: 'Stores organizations, entities, bank accounts, cash flows, funding plans, investigations, scenarios, approvals, and audit logs.',
    inputs: 'ORM queries and transactions from backend services.',
    outputs: 'Persisted financial records and seeded synthetic fixtures.',
    connectsTo: ['api', 'engines', 'verification'],
    route: '/global-treasury',
    routeLabel: 'Open Entities & Accounts',
  },
]

const PIPELINE_STEPS = [
  { step: '01', label: 'Data Input', desc: 'Seeded synthetic corporate fixtures (SQLite/PostgreSQL) plus client-side CSV statement upload & validation (/data-import).' },
  { step: '02', label: 'Validation', desc: 'Checks date format (YYYY-MM-DD), numeric amounts, missing fields, and duplicate transaction rows.' },
  { step: '03', label: 'Normalization', desc: 'Standardizes monetary values using Python Decimal precision and ISO currency codes.' },
  { step: '04', label: 'Entity Mapping', desc: 'Associates accounts, receivables, payables, and reserve policies to legal entities (US, UK, SG, IN, UAE, EU).' },
  { step: '05', label: 'Cash Flow Processing', desc: 'Aggregates daily inflows, outflows, and opening balances across 7-, 30-, and 90-day horizons.' },
  { step: '06', label: 'Financial Analysis', desc: 'Detects reserve breaches, computes funding gaps, runs FX stress tests, and solves OR-Tools optimization.' },
  { step: '07', label: 'Treasury Outputs', desc: 'Verified recommendations, scenario comparisons, reports, CSV exports, and approval requests.' },
]

const ENGINES = [
  {
    title: 'Liquidity Forecasting',
    status: 'Implemented',
    inputs: 'Opening balances, scheduled inflows/outflows, min reserve.',
    method: 'Deterministic Python Decimal daily roll-forward.',
    outputs: 'Daily closing cash series, breach day, funding gap.',
    route: '/liquidity',
  },
  {
    title: 'Funding Optimization',
    status: 'Implemented',
    inputs: 'Funding gap, intercompany/bank limits, APR, fees, duration.',
    method: 'Google OR-Tools CBC mixed-integer/linear solver.',
    outputs: 'Lowest-cost feasible allocation vs bank-only alternative.',
    route: '/funding',
  },
  {
    title: 'Scenario Simulation',
    status: 'Implemented',
    inputs: 'Payment delay, supplier shift, IC caps, bank rate, FX rate.',
    method: 'Re-runs liquidity + optimizer + FX stress vs baseline.',
    outputs: 'Delta KPIs, risk level, trajectory & allocation comparison.',
    route: '/scenarios',
  },
  {
    title: 'FX Risk Analysis',
    status: 'Implemented',
    inputs: 'Exposed balances, currency pair, base vs stressed rate.',
    method: 'Deterministic Python Decimal sensitivity calculation.',
    outputs: 'Absolute & percentage FX translation impact.',
    route: '/fx',
  },
  {
    title: 'Verification Engine',
    status: 'Implemented',
    inputs: 'Proposed allocation, caps, reserves, duration, total cost.',
    method: 'Independent Python recalculation & constraint checker.',
    outputs: 'VERIFIED/REJECTED status with itemized PASS/FAIL checks.',
    route: '/governance',
  },
]

const STACK_CATEGORIES = [
  {
    cat: 'Frontend',
    items: [
      ['React 18 + TypeScript 5.7', 'Component architecture and static type safety'],
      ['Vite 6 + Tailwind CSS 3', 'Fast bundling and responsive design tokens'],
      ['React Router v6', 'Multi-page module routing'],
      ['TanStack Query + Axios', 'Server-state caching and REST communication'],
      ['Recharts + Lucide React', 'Interactive financial charts and icons'],
    ],
  },
  {
    cat: 'Backend',
    items: [
      ['FastAPI + Uvicorn', 'Typed REST API and async ASGI server'],
      ['Pydantic v2', 'Request/response validation and settings'],
      ['SSE-Starlette', 'Real-time agent execution event streaming'],
      ['python-jose + passlib', 'JWT bearer auth and bcrypt password hashing'],
    ],
  },
  {
    cat: 'Database',
    items: [
      ['SQLAlchemy 2 + Alembic', 'ORM modeling and schema management'],
      ['SQLite / PostgreSQL', 'Zero-config local/demo DB with psycopg2-binary support'],
    ],
  },
  {
    cat: 'AI & Optimization',
    items: [
      ['LangGraph + LangChain Core', 'Structured multi-agent investigation orchestration'],
      ['LangChain Ollama', 'Optional local LLM (Qwen3.5) with deterministic fallback'],
      ['Google OR-Tools (CBC)', 'Constraint-based minimum-cost funding solver'],
      ['Pandas / NumPy / SciPy', 'Numerical and tabular data processing'],
    ],
  },
  {
    cat: 'Deployment',
    items: [
      ['Vercel', 'Frontend static hosting with SPA routing'],
      ['Render / Cloudflare Tunnel', 'Backend API hosting and HTTPS tunneling'],
    ],
  },
]

export const ArchitecturePage: React.FC = () => {
  const navigate = useNavigate()
  const [tab, setTab] = useState<ArchTab>('overview')
  const [selectedId, setSelectedId] = useState<string>('orchestrator')

  const selectedNode = SYSTEM_NODES.find((n) => n.id === selectedId) || SYSTEM_NODES[0]

  const tabs: { id: ArchTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: 'overview', label: 'System Overview', icon: Layers },
    { id: 'pipeline', label: 'Data Pipeline', icon: Database },
    { id: 'ai', label: 'AI Orchestration', icon: Bot },
    { id: 'engines', label: 'Financial Engines', icon: Cpu },
    { id: 'governance', label: 'Stack & Security', icon: ShieldCheck },
  ]

  return (
    <div className="space-y-6">
      <div>
        <div className="text-[11px] font-bold uppercase tracking-widest text-brand">
          Inside Trezora
        </div>
        <h1 className="text-2xl font-bold text-ink tracking-tight mt-0.5">
          Engineered for intelligent treasury decisions.
        </h1>
        <p className="text-xs text-ink-muted mt-1 max-w-2xl">
          Verified architecture mapped directly to the repository — separating deterministic financial math from AI orchestration and governance.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-line pb-3">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors ${
              tab === id
                ? 'bg-brand text-white'
                : 'bg-surface border border-line text-ink-muted hover:text-ink'
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
            {label}
          </button>
        ))}
      </div>

      {/* Tab 1: Interactive System Overview */}
      {tab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <div className="lg:col-span-7 space-y-2">
            {SYSTEM_NODES.map((node, idx) => {
              const active = node.id === selectedId
              const connected = selectedNode.connectsTo.includes(node.id)
              return (
                <React.Fragment key={node.id}>
                  <button
                    onClick={() => setSelectedId(node.id)}
                    className={`w-full text-left p-4 rounded-xl border transition-all flex items-center justify-between gap-3 ${
                      active
                        ? 'bg-brand-soft border-brand shadow-sm'
                        : connected
                        ? 'bg-surface border-brand/40'
                        : 'bg-surface border-line hover:border-brand/30'
                    }`}
                  >
                    <div>
                      <div className="text-[10px] font-bold uppercase tracking-wider text-ink-muted">
                        {node.layer}
                      </div>
                      <div className="text-sm font-bold text-ink mt-0.5">{node.title}</div>
                    </div>
                    <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full bg-surface-2 border border-line text-ink-muted shrink-0">
                      {active ? 'Selected' : connected ? 'Connected' : 'Inspect'}
                    </span>
                  </button>
                  {idx < SYSTEM_NODES.length - 1 && (
                    <div className="flex justify-center">
                      <ArrowDown className="w-3.5 h-3.5 text-ink-muted/60" />
                    </div>
                  )}
                </React.Fragment>
              )
            })}
          </div>

          <div className="lg:col-span-5 rounded-2xl border border-line bg-surface p-5 shadow-card space-y-4 text-xs lg:sticky lg:top-20">
            <div>
              <div className="text-[10px] font-bold uppercase tracking-widest text-brand">
                {selectedNode.layer}
              </div>
              <h2 className="text-lg font-bold text-ink mt-0.5">{selectedNode.title}</h2>
            </div>

            <div>
              <div className="font-bold text-ink mb-1">Responsibility</div>
              <p className="text-ink-muted leading-relaxed">{selectedNode.role}</p>
            </div>

            <div>
              <div className="font-bold text-ink mb-1">Inputs</div>
              <p className="text-ink-muted">{selectedNode.inputs}</p>
            </div>

            <div>
              <div className="font-bold text-ink mb-1">Outputs</div>
              <p className="text-ink-muted">{selectedNode.outputs}</p>
            </div>

            {selectedNode.route && (
              <button
                onClick={() => navigate(selectedNode.route!)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand hover:bg-brand-hover text-white font-semibold transition-colors"
              >
                {selectedNode.routeLabel}
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>
      )}

      {/* Tab 2: Financial Data Pipeline */}
      {tab === 'pipeline' && (
        <div className="space-y-4">
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-800 dark:text-amber-200">
            <strong>Data Source Transparency:</strong> Prototype uses seeded synthetic fixtures and client-side CSV ingestion. Live banking API connectors are planned, not currently connected.
          </div>
          <div className="space-y-2.5">
            {PIPELINE_STEPS.map((p, idx) => (
              <React.Fragment key={p.step}>
                <div className="rounded-xl border border-line bg-surface p-4 shadow-card flex items-start gap-4">
                  <span className="font-mono text-xs font-bold px-2 py-1 rounded-md bg-brand-soft text-brand shrink-0">
                    {p.step}
                  </span>
                  <div>
                    <div className="text-sm font-bold text-ink">{p.label}</div>
                    <p className="text-xs text-ink-muted mt-0.5 leading-relaxed">{p.desc}</p>
                  </div>
                </div>
                {idx < PIPELINE_STEPS.length - 1 && (
                  <div className="flex justify-center">
                    <ArrowDown className="w-3.5 h-3.5 text-ink-muted/60" />
                  </div>
                )}
              </React.Fragment>
            ))}
          </div>
        </div>
      )}

      {/* Tab 3: AI Orchestration */}
      {tab === 'ai' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-3 text-xs">
            <div className="font-bold uppercase tracking-wider text-brand">LangGraph Execution Model</div>
            <p className="text-ink-muted leading-relaxed">
              Every investigation executes a structured backend graph in <code className="font-mono">backend/app/agents/orchestrator.py</code>. Deterministic Python tools perform all financial math before any summary is generated.
            </p>
            <div className="space-y-2 pt-2">
              {[
                ['1. Treasury Manager Agent', 'Orchestrates the investigation plan'],
                ['2. Cash Flow & Liquidity Agents', 'Inspect balances, flows, and reserve gaps'],
                ['3. FX Risk Agent', 'Evaluates currency translation exposure'],
                ['4. Funding & Optimization Agents', 'Runs Google OR-Tools CBC solver'],
                ['5. Compliance & Verification Agents', 'Checks internal policies & recalculates totals'],
                ['6. Reporting Agent', 'Packages executive summary & evidence'],
              ].map(([name, role]) => (
                <div key={name} className="p-2.5 rounded-lg bg-surface-2 border border-line flex justify-between gap-2">
                  <span className="font-semibold text-ink">{name}</span>
                  <span className="text-ink-muted text-right">{role}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-3 text-xs">
            <div className="font-bold uppercase tracking-wider text-ink">Fallback &amp; Safety Design</div>
            <ul className="space-y-2.5 text-ink-muted leading-relaxed">
              <li className="flex items-start gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <span><strong className="text-ink">Zero LLM Math:</strong> LLMs never compute balances, interest, or allocations.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <span><strong className="text-ink">Deterministic Fallback:</strong> If local Ollama is offline, the system completes every calculation and outputs a transparent fallback explanation.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <span><strong className="text-ink">No Autonomous Execution:</strong> Proposals require explicit human approval via RBAC.</span>
              </li>
            </ul>
            <button
              onClick={() => navigate('/intelligence')}
              className="mt-2 inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand hover:bg-brand-hover text-white font-semibold transition-colors"
            >
              Open Intelligence Command Center <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Tab 4: Financial Intelligence Engines */}
      {tab === 'engines' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {ENGINES.map((eng) => (
            <div key={eng.title} className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-2.5 text-xs flex flex-col justify-between">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-bold text-ink">{eng.title}</span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 text-[10px] font-semibold">
                    {eng.status}
                  </span>
                </div>
                <div><strong className="text-ink">Inputs:</strong> <span className="text-ink-muted">{eng.inputs}</span></div>
                <div><strong className="text-ink">Method:</strong> <span className="text-ink-muted">{eng.method}</span></div>
                <div><strong className="text-ink">Outputs:</strong> <span className="text-ink-muted">{eng.outputs}</span></div>
              </div>
              <button
                onClick={() => navigate(eng.route)}
                className="inline-flex items-center gap-1 font-semibold text-brand hover:underline pt-1 w-fit"
              >
                Open Module <ArrowRight className="w-3 h-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Tab 5: Verified Stack & Security */}
      {tab === 'governance' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {STACK_CATEGORIES.map((group) => (
              <div key={group.cat} className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-2.5 text-xs">
                <div className="font-bold uppercase tracking-wider text-brand">{group.cat}</div>
                <div className="divide-y divide-line">
                  {group.items.map(([name, reason]) => (
                    <div key={name} className="py-2">
                      <div className="font-semibold text-ink">{name}</div>
                      <div className="text-ink-muted">{reason}</div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-3 text-xs">
            <div className="flex items-center gap-2 font-bold uppercase tracking-wider text-ink">
              <Lock className="w-4 h-4 text-brand" /> Security &amp; Governance Controls
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                ['Implemented', 'JWT authentication, bcrypt hashing, and RBAC permission checks (5 demo roles).'],
                ['Implemented', 'Human approval gate blocking unauthorized roles from approving plans (403).'],
                ['Implemented', 'Append-only audit trail recording optimization, scenario, and approval events.'],
                ['Implemented', 'Pydantic request validation and CORS origin restriction for deployed frontend.'],
                ['Planned / Out of Scope', 'Live bank API OAuth integrations, MFA/SSO, and real payment rail execution.'],
                ['Planned / Out of Scope', 'SOC 2 / regulatory certification (prototype uses synthetic data only).'],
              ].map(([status, text]) => (
                <div key={text} className="p-3 rounded-lg bg-surface-2 border border-line space-y-1">
                  <span
                    className={`inline-block text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${
                      status === 'Implemented'
                        ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                        : 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
                    }`}
                  >
                    {status}
                  </span>
                  <div className="text-ink-muted">{text}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
