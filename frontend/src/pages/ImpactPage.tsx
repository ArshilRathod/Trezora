import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Coins,
  RefreshCw,
  ShieldCheck,
  TrendingDown,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../services/api'
import { formatUSD } from '../utils/format'

export const ImpactPage: React.FC = () => {
  const navigate = useNavigate()

  const [dashboard, setDashboard] = useState<any>(null)
  const [forecast, setForecast] = useState<any>(null)
  const [optResult, setOptResult] = useState<any>(null)
  const [durationDays, setDurationDays] = useState(30)
  const [sgCapUsd, setSgCapUsd] = useState(2000000)
  const [loading, setLoading] = useState(true)
  const [recalcLoading, setRecalcLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showEvidence, setShowEvidence] = useState(false)

  const loadImpact = async (dur = durationDays, sgCap = sgCapUsd, isInitial = false) => {
    if (isInitial) setLoading(true)
    else setRecalcLoading(true)
    setError(null)
    try {
      const [dashRes, fcRes, optRes] = await Promise.all([
        api.get('/treasury/dashboard', { params: { horizon_days: 30 } }),
        api.get('/liquidity/forecast', { params: { entity_code: 'US', horizon_days: 30 } }),
        api.post('/funding/optimize', {
          entity_code: 'US',
          duration_days: dur,
          custom_source_limits: { IC_SG: sgCap },
        }),
      ])
      setDashboard(dashRes.data)
      setForecast(fcRes.data)
      setOptResult(optRes.data)
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Unable to compute business impact. Ensure the backend API is running.')
    } finally {
      setLoading(false)
      setRecalcLoading(false)
    }
  }

  useEffect(() => {
    loadImpact(30, 2000000, true)
  }, [])

  const opt = optResult?.optimization
  const ver = optResult?.verification
  const allocs: any[] = opt?.allocations || []
  const reqFunding = forecast?.required_funding_usd ?? opt?.required_amount_usd ?? 0
  const minReserve = forecast?.min_cash_reserve_usd ?? forecast?.min_reserve_usd ?? 0
  const minBefore = forecast?.min_projected_balance_usd ?? 0
  const minAfter = minBefore + (opt?.allocated_amount_usd ?? 0)
  const optCost = opt?.total_cost_usd ?? 0
  const bankOnlyCost = opt?.alternative_bank_only_cost_usd ?? 0
  const savingsUsd = opt?.savings_usd ?? 0
  const savingsPct = opt?.savings_pct ?? 0

  const costComparisonChart = opt
    ? [
        { name: 'Bank-Only Alternative', Cost: bankOnlyCost },
        { name: 'OR-Tools Optimized', Cost: optCost },
      ]
    : []

  if (loading) {
    return (
      <div className="py-16 text-center text-sm text-ink-muted animate-pulse">
        Computing verified business impact from backend engines…
      </div>
    )
  }

  if (error) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center space-y-3">
        <div className="text-sm font-semibold text-rose-700 dark:text-rose-200">{error}</div>
        <button
          onClick={() => loadImpact(durationDays, sgCapUsd, true)}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand text-white text-xs font-semibold"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Retry
        </button>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-widest text-brand">
            Business Impact &amp; Results
          </div>
          <h1 className="text-2xl font-bold text-ink tracking-tight mt-0.5">
            How Trezora improves treasury decisions.
          </h1>
          <p className="text-xs text-ink-muted mt-1 max-w-2xl">
            Every figure below is computed live by the backend engine using synthetic demonstration data — estimated potential savings, not realized live banking returns.
          </p>
        </div>

        <span className="text-[10px] font-semibold uppercase tracking-wider px-2.5 py-1 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-700 dark:text-amber-300 w-fit shrink-0">
          Synthetic Demo Data • Actual Engine Calculation
        </span>
      </div>

      {/* 4 Core Outcome KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="p-4 rounded-xl border border-line bg-surface shadow-card">
          <div className="flex items-center justify-between text-[11px] text-ink-muted">
            <span>Liquidity Gap Detected</span>
            <Activity className="w-3.5 h-3.5 text-rose-500" />
          </div>
          <div className="text-xl font-bold font-mono text-ink mt-1">{formatUSD(reqFunding, true)}</div>
          <div className="text-[10px] text-ink-muted mt-0.5">US subsidiary • 30d horizon</div>
        </div>

        <div className="p-4 rounded-xl border border-line bg-surface shadow-card">
          <div className="flex items-center justify-between text-[11px] text-ink-muted">
            <span>Optimized Financing Cost</span>
            <Coins className="w-3.5 h-3.5 text-brand" />
          </div>
          <div className="text-xl font-bold font-mono text-ink mt-1">{formatUSD(optCost)}</div>
          <div className="text-[10px] text-ink-muted mt-0.5">vs {formatUSD(bankOnlyCost)} bank-only</div>
        </div>

        <div className="p-4 rounded-xl border border-emerald-500/30 bg-emerald-500/5 shadow-card">
          <div className="flex items-center justify-between text-[11px] text-emerald-700 dark:text-emerald-300 font-semibold">
            <span>Est. Potential Saving</span>
            <TrendingDown className="w-3.5 h-3.5" />
          </div>
          <div className="text-xl font-bold font-mono text-emerald-700 dark:text-emerald-400 mt-1">
            {formatUSD(savingsUsd)}
          </div>
          <div className="text-[10px] text-emerald-700/80 dark:text-emerald-300/80 mt-0.5">
            {savingsPct.toFixed(2)}% cost reduction ({durationDays}d)
          </div>
        </div>

        <div className="p-4 rounded-xl border border-line bg-surface shadow-card">
          <div className="flex items-center justify-between text-[11px] text-ink-muted">
            <span>Verification Status</span>
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
          </div>
          <div className="text-xl font-bold text-ink mt-1">
            {ver?.verified ? 'VERIFIED' : 'REVIEW'}
          </div>
          <div className="text-[10px] text-ink-muted mt-0.5">
            {ver?.checks?.length || 0} checks run • Human sign-off required
          </div>
        </div>
      </div>

      {/* Interactive Assumption Tester + Cost Comparison Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Interactive Control */}
        <div className="lg:col-span-5 rounded-2xl border border-line bg-surface p-5 shadow-card space-y-4 text-xs">
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-brand">
              Interactive Impact Demo
            </div>
            <p className="text-ink-muted mt-1">
              Change real inputs below to recalculate the OR-Tools funding plan and potential cost savings live.
            </p>
          </div>

          <label className="block space-y-1">
            <div className="flex justify-between">
              <span className="text-ink-muted">Funding Duration (days)</span>
              <span className="font-mono font-semibold text-ink">{durationDays}d</span>
            </div>
            <input
              type="range"
              min={7}
              max={90}
              step={1}
              value={durationDays}
              onChange={(e) => setDurationDays(Number(e.target.value))}
              className="w-full"
            />
          </label>

          <label className="block space-y-1">
            <div className="flex justify-between">
              <span className="text-ink-muted">Singapore Intercompany Cap</span>
              <span className="font-mono font-semibold text-ink">{formatUSD(sgCapUsd, true)}</span>
            </div>
            <input
              type="range"
              min={500000}
              max={3000000}
              step={250000}
              value={sgCapUsd}
              onChange={(e) => setSgCapUsd(Number(e.target.value))}
              className="w-full"
            />
          </label>

          <button
            onClick={() => loadImpact(durationDays, sgCapUsd, false)}
            disabled={recalcLoading}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-brand hover:bg-brand-hover text-white font-semibold transition-colors disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${recalcLoading ? 'animate-spin' : ''}`} />
            {recalcLoading ? 'Recalculating…' : 'Recalculate Impact'}
          </button>

          {/* Before / After Reserve Compliance */}
          <div className="pt-3 border-t border-line space-y-2">
            <div className="font-bold text-ink">Reserve Compliance (Before vs After)</div>
            <div className="flex justify-between">
              <span className="text-ink-muted">Before Funding (Min Cash)</span>
              <span className="font-mono font-semibold text-rose-600 dark:text-rose-400">
                {formatUSD(minBefore, true)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-muted">After Proposed Funding</span>
              <span className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                {formatUSD(minAfter, true)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-muted">Required Minimum Reserve</span>
              <span className="font-mono text-ink-muted">{formatUSD(minReserve, true)}</span>
            </div>
          </div>
        </div>

        {/* Comparison Chart + Allocation Table */}
        <div className="lg:col-span-7 space-y-4">
          <div className="rounded-2xl border border-line bg-surface p-5 shadow-card">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h2 className="text-sm font-bold text-ink">Financing Cost Comparison</h2>
                <p className="text-[11px] text-ink-muted">Bank-Only vs OR-Tools Optimized ({durationDays}-day term)</p>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-surface-2 border border-line text-ink-muted">
                ACT/365 Simple Interest
              </span>
            </div>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={costComparisonChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
                  <XAxis dataKey="name" stroke="var(--slate-500)" fontSize={11} />
                  <YAxis tickFormatter={(v) => `$${(v / 1e3).toFixed(0)}K`} stroke="var(--slate-500)" fontSize={11} />
                  <Tooltip formatter={(val: any) => formatUSD(Number(val))} />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Bar dataKey="Cost" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {allocs.length > 0 && (
            <div className="rounded-2xl border border-line bg-surface p-5 shadow-card">
              <h2 className="text-sm font-bold text-ink mb-3">Proposed Allocation Breakdown</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-ink-muted border-b border-line">
                      <th className="py-2 pr-3 font-medium">Funding Source</th>
                      <th className="py-2 pr-3 font-medium text-right">Allocated</th>
                      <th className="py-2 pr-3 font-medium text-right">Interest</th>
                      <th className="py-2 font-medium text-right">Total Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {allocs.map((a: any) => (
                      <tr key={a.source_code}>
                        <td className="py-2 pr-3 font-semibold text-ink">{a.source_name || a.source_code}</td>
                        <td className="py-2 pr-3 text-right font-mono text-ink">{formatUSD(a.amount_usd ?? a.allocated_amount_usd ?? 0, true)}</td>
                        <td className="py-2 pr-3 text-right font-mono text-ink-muted">{formatUSD(a.interest_cost_usd || 0)}</td>
                        <td className="py-2 text-right font-mono font-semibold text-ink">{formatUSD(a.total_cost_usd || 0)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Expandable Evidence & Methodology */}
      <div className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-3">
        <button
          type="button"
          onClick={() => setShowEvidence((v) => !v)}
          className="w-full flex items-center justify-between text-left"
        >
          <span className="text-xs font-bold uppercase tracking-wider text-ink">
            Calculation Evidence &amp; Verification Methodology
          </span>
          {showEvidence ? <ChevronUp className="w-4 h-4 text-ink-muted" /> : <ChevronDown className="w-4 h-4 text-ink-muted" />}
        </button>

        {showEvidence && (
          <div className="pt-3 border-t border-line space-y-3 text-xs text-ink-muted leading-relaxed">
            <p>
              <strong className="text-ink">Formula:</strong>{' '}
              <code className="font-mono">Total Cost = Principal × Annual Rate × (Days / 365) + Variable Fee + Fixed Fee</code>
            </p>
            <p>
              <strong className="text-ink">Source Data:</strong> Synthetic group cash{' '}
              <strong className="text-ink">{formatUSD(dashboard?.total_global_cash_usd || 0, true)}</strong> across{' '}
              {dashboard?.legal_entities_count || 0} entities. No live banking APIs connected.
            </p>
            {(ver?.checks || []).length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                {ver.checks.map((c: any, idx: number) => (
                  <div key={idx} className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-surface-2 border border-line">
                    <span className="text-ink">{c.name || c.check || c.description}</span>
                    <span className={`inline-flex items-center gap-1 font-mono text-[10px] ${c.passed ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600'}`}>
                      {c.passed ? <CheckCircle2 className="w-3 h-3" /> : <AlertTriangle className="w-3 h-3" />}
                      {c.passed ? 'PASS' : 'FAIL'}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Connected Module Links */}
      <div className="flex flex-wrap gap-2.5">
        {[
          { label: 'Liquidity Analysis', to: '/liquidity?entity=US' },
          { label: 'Funding Optimizer', to: '/funding' },
          { label: 'Scenario Lab', to: '/scenarios' },
          { label: 'AI Intelligence', to: '/intelligence' },
          { label: 'Approvals', to: '/approvals' },
          { label: 'Reports', to: '/reports' },
        ].map((link) => (
          <button
            key={link.to}
            onClick={() => navigate(link.to)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-line bg-surface hover:border-brand/50 text-xs font-semibold text-ink transition-colors"
          >
            {link.label}
            <ArrowRight className="w-3 h-3 text-brand" />
          </button>
        ))}
      </div>
    </div>
  )
}
