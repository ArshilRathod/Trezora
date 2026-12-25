import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bot,
  Building2,
  Coins,
  Globe2,
  Landmark,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react'
import { api } from '../services/api'
import { ErrorState, LoadingState, MetricCard } from '../components/ui'
import { formatUSD } from '../utils/format'

export const OverviewPage: React.FC = () => {
  const navigate = useNavigate()

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['dashboard', 30],
    queryFn: async () => (await api.get('/treasury/dashboard', { params: { horizon_days: 30 } })).data,
  })

  if (isLoading) return <LoadingState label="Computing global treasury position..." />
  if (error || !data) {
    return (
      <ErrorState
        message="Failed to load dashboard. Ensure the backend API is running on port 8000."
        onRetry={() => refetch()}
      />
    )
  }

  const entitiesAtRisk = data.entities_at_risk || []

  const journeySteps = [
    {
      step: 1,
      title: 'Cash & Liquidity',
      desc: `Detect the ${formatUSD(data.total_funding_required_usd, true)} subsidiary shortfall using deterministic daily cash forecasting.`,
      tag: 'Zero LLM Math',
      to: '/liquidity?entity=US',
      icon: Activity,
      accent: 'text-rose-500 bg-rose-500/10 border-rose-500/25',
    },
    {
      step: 2,
      title: 'Entities & Accounts',
      desc: `See where ${formatUSD(data.group_global_cash_usd, true)} sits across ${data.legal_entities_count} subsidiaries while US runs short.`,
      tag: 'Consolidated View',
      to: '/global-treasury',
      icon: Building2,
      accent: 'text-sky-500 bg-sky-500/10 border-sky-500/25',
    },
    {
      step: 3,
      title: 'Funding & Debt',
      desc: 'Run Google OR-Tools constraint optimization to pick the lowest-cost intercompany / credit plan.',
      tag: 'OR-Tools Solver',
      to: '/funding',
      icon: Coins,
      accent: 'text-emerald-500 bg-emerald-500/10 border-emerald-500/25',
    },
    {
      step: 4,
      title: 'FX & Risk',
      desc: 'Quantify unhedged currency exposure and stress-test rate shocks before moving funds cross-border.',
      tag: 'Risk Analytics',
      to: '/fx',
      icon: Globe2,
      accent: 'text-amber-500 bg-amber-500/10 border-amber-500/25',
    },
    {
      step: 5,
      title: 'AI & Insights',
      desc: 'Watch 9 LangGraph agents invoke real backend tools and use the grounded AI Copilot.',
      tag: '9-Agent Live Flow',
      to: '/ai',
      icon: Bot,
      accent: 'text-teal-500 bg-teal-500/10 border-teal-500/25',
    },
    {
      step: 6,
      title: 'Approvals & Governance',
      desc: 'Enforce role-based human sign-off (RBAC) with policy checks and an append-only audit trail.',
      tag: 'Human Governance',
      to: '/approvals',
      icon: ShieldCheck,
      accent: 'text-brand bg-brand-soft border-brand/25',
    },
  ]

  return (
    <div className="space-y-6">
      {/* Crisp Executive Hero */}
      <section className="rounded-2xl border border-line bg-surface p-6 lg:p-8 shadow-card">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-brand-soft text-brand-ink text-[11px] font-semibold uppercase tracking-wider">
              Self-Guided Prototype Walkthrough
            </span>
            <h1 className="text-2xl lg:text-3xl font-bold text-ink tracking-tight mt-3 leading-snug">
              Global surplus does not guarantee local liquidity.
            </h1>
            <p className="text-sm text-ink-muted mt-2 leading-relaxed">
              Aurelia Global holds <strong className="text-ink">{formatUSD(data.group_global_cash_usd, true)}</strong> across{' '}
              {data.legal_entities_count} subsidiaries, yet a Week 1 timing crunch pushes a subsidiary below reserve.
              Explore each tool one page at a time in the order below — no crowded single-page dashboard.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <button
              onClick={() => navigate('/liquidity?entity=US')}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-brand hover:bg-brand-hover text-white text-sm font-semibold transition-colors shadow-sm"
            >
              Start Step 1: Liquidity
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </section>

      {/* 4 Key Headline Numbers */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Total Global Cash"
          value={formatUSD(data.total_global_cash_usd, true)}
          subtext={`${data.legal_entities_count} legal entities • USD eq.`}
          icon={<Landmark className="w-4 h-4" />}
          tone="teal"
        />
        <MetricCard
          label="30d Obligations"
          value={formatUSD(data.total_obligations_usd, true)}
          subtext={`Inflows: ${formatUSD(data.total_scheduled_inflows_usd, true)}`}
          icon={<AlertTriangle className="w-4 h-4" />}
        />
        <MetricCard
          label="Net Liquidity Position"
          value={formatUSD(data.net_liquidity_position_usd, true)}
          subtext={`Surplus: ${formatUSD(data.available_surplus_usd, true)}`}
          icon={<TrendingUp className="w-4 h-4" />}
          tone={data.net_liquidity_position_usd >= 0 ? 'emerald' : 'rose'}
        />
        <MetricCard
          label="Funding Required"
          value={formatUSD(data.total_funding_required_usd, true)}
          subtext={
            entitiesAtRisk.length > 0
              ? `${entitiesAtRisk.map((e: any) => e.code).join(', ')} breach Day ${entitiesAtRisk[0].first_breach_day}`
              : 'All reserves satisfied'
          }
          icon={<Coins className="w-4 h-4" />}
          tone={data.total_funding_required_usd > 0 ? 'rose' : 'emerald'}
        />
      </div>

      {/* Clean 6-Step Tool Directory (One Page Per Tool) */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <div>
            <h2 className="text-base font-bold text-ink">Step-by-Step Prototype Modules</h2>
            <p className="text-xs text-ink-muted">Click any module to open it on its own dedicated page, or follow Steps 1 → 6 in order.</p>
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {journeySteps.map((s) => (
            <button
              key={s.step}
              onClick={() => navigate(s.to)}
              className="group text-left p-5 rounded-2xl border border-line bg-surface hover:border-brand/50 shadow-card transition-all flex flex-col justify-between gap-4"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <div className={`inline-flex items-center gap-2 px-2.5 py-1 rounded-lg border text-xs font-semibold ${s.accent}`}>
                    <s.icon className="w-3.5 h-3.5" />
                    Step {s.step}
                  </div>
                  <span className="text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full bg-surface-2 border border-line text-ink-muted">
                    {s.tag}
                  </span>
                </div>
                <div className="text-sm font-bold text-ink group-hover:text-brand transition-colors">
                  {s.title}
                </div>
                <p className="text-xs text-ink-muted mt-1.5 leading-relaxed">{s.desc}</p>
              </div>
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand">
                Open Module
                <ArrowRight className="w-3.5 h-3.5 transition-transform group-hover:translate-x-0.5" />
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
