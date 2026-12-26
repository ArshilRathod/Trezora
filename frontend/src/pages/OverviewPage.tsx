import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  Bot,
  Landmark,
  ShieldAlert,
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
        message="Unable to load treasury data. Ensure the backend API is running."
        onRetry={() => refetch()}
      />
    )
  }

  const entitiesAtRisk = data.entities_at_risk || []
  const topRisk = entitiesAtRisk[0]
  const entities = data.cash_by_entity || []

  return (
    <div className="space-y-6">
      {/* Compact Value Prop Header */}
      <section className="rounded-2xl border border-line bg-surface p-6 shadow-card">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-ink tracking-tight">
              Treasury Position Overview
            </h1>
            <p className="text-sm text-ink-muted mt-1">
              Predict → Detect → Explain → Simulate → Recommend.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              onClick={() => navigate('/scenarios')}
              className="px-4 py-2 rounded-lg border border-line bg-surface-2 hover:bg-navy-750 text-xs font-semibold text-ink transition-colors"
            >
              Simulate Scenarios
            </button>
            <button
              onClick={() => navigate('/liquidity?entity=US')}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand hover:bg-brand-hover text-white text-xs font-semibold transition-colors"
            >
              Investigate Risk
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </section>

      {/* 5 Essential Primary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3.5">
        <MetricCard
          label="Total Available Cash"
          value={formatUSD(data.total_global_cash_usd, true)}
          subtext={`${data.legal_entities_count} legal entities`}
          icon={<Landmark className="w-4 h-4" />}
          tone="teal"
        />
        <MetricCard
          label="30d Cash Inflows"
          value={formatUSD(data.total_scheduled_inflows_usd, true)}
          subtext="Scheduled inflows"
          icon={<ArrowDownLeft className="w-4 h-4" />}
          tone="emerald"
        />
        <MetricCard
          label="30d Cash Outflows"
          value={formatUSD(data.total_obligations_usd, true)}
          subtext="Scheduled obligations"
          icon={<ArrowUpRight className="w-4 h-4" />}
        />
        <MetricCard
          label="Forecasted Liquidity"
          value={formatUSD(data.net_liquidity_position_usd, true)}
          subtext={`Surplus: ${formatUSD(data.available_surplus_usd, true)}`}
          icon={<TrendingUp className="w-4 h-4" />}
          tone={data.net_liquidity_position_usd >= 0 ? 'emerald' : 'rose'}
        />
        <MetricCard
          label="Active Risk Alerts"
          value={String(entitiesAtRisk.length)}
          subtext={topRisk ? `${topRisk.code} breach Day ${topRisk.first_breach_day}` : 'All reserves healthy'}
          icon={<ShieldAlert className="w-4 h-4" />}
          tone={entitiesAtRisk.length > 0 ? 'rose' : 'emerald'}
        />
      </div>

      {/* Main Split: Treasury Intelligence Alert + Cash Distribution by Entity */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Treasury Intelligence Alert */}
        <div className="lg:col-span-5 rounded-2xl border border-line bg-surface p-5 shadow-card flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-rose-600 dark:text-rose-400">
                <AlertTriangle className="w-4 h-4" />
                Treasury Intelligence
              </span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-surface-2 border border-line text-ink-muted">
                Deterministic Alert
              </span>
            </div>

            {topRisk ? (
              <div className="space-y-2 text-xs">
                <div className="text-sm font-bold text-ink">
                  {topRisk.code} faces a {formatUSD(data.total_funding_required_usd, true)} liquidity shortfall
                </div>
                <p className="text-ink-muted leading-relaxed">
                  <strong>Why it matters:</strong> Reserve breach projected on <strong>Day {topRisk.first_breach_day}</strong> despite group-wide surplus.
                </p>
                <p className="text-ink-muted leading-relaxed">
                  <strong>Next step:</strong> Compare intercompany funding vs credit lines in Funding &amp; Cash Flow, then verify with AI Copilot.
                </p>
              </div>
            ) : (
              <div className="text-xs text-ink-muted">
                All subsidiaries remain above minimum cash reserves over the next 30 days.
              </div>
            )}
          </div>

          <div className="flex flex-wrap gap-2 pt-2 border-t border-line">
            <button
              onClick={() => navigate('/funding')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-brand-soft text-brand text-xs font-semibold hover:opacity-90 transition-opacity"
            >
              <Activity className="w-3.5 h-3.5" />
              Funding Optimizer
            </button>
            <button
              onClick={() => navigate('/ai')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-line bg-surface-2 text-ink text-xs font-semibold hover:border-brand/40 transition-colors"
            >
              <Bot className="w-3.5 h-3.5" />
              Ask AI Copilot
            </button>
          </div>
        </div>

        {/* Cash Distribution Table */}
        <div className="lg:col-span-7 rounded-2xl border border-line bg-surface p-5 shadow-card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-ink">Cash Position by Entity</h2>
            <button
              onClick={() => navigate('/global-treasury')}
              className="text-xs font-semibold text-brand hover:underline"
            >
              View All →
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-ink-muted border-b border-line">
                  <th className="py-2 pr-3 font-medium">Entity</th>
                  <th className="py-2 pr-3 font-medium">Currency</th>
                  <th className="py-2 pr-3 font-medium text-right">Cash (USD Eq.)</th>
                  <th className="py-2 font-medium text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {entities.map((e: any) => {
                  const atRisk = entitiesAtRisk.some((r: any) => r.code === e.code)
                  return (
                    <tr
                      key={e.code}
                      onClick={() => navigate(`/liquidity?entity=${e.code}`)}
                      className="hover:bg-surface-2 cursor-pointer transition-colors"
                    >
                      <td className="py-2.5 pr-3 font-semibold text-ink">
                        {e.code} <span className="font-normal text-ink-muted">• {e.name}</span>
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-ink-muted">{e.currency || 'USD'}</td>
                      <td className="py-2.5 pr-3 text-right font-mono tabular-nums font-medium text-ink">
                        {formatUSD(e.cash_usd, true)}
                      </td>
                      <td className="py-2.5 text-right">
                        <span
                          className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                            atRisk
                              ? 'bg-rose-500/15 text-rose-600 dark:text-rose-300'
                              : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                          }`}
                        >
                          {atRisk ? 'At Risk' : 'Healthy'}
                        </span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  )
}
