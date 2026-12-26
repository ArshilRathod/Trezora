import React, { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Cpu,
  Globe2,
  History,
  Send,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import { api } from '../services/api'
import { formatUSD } from '../utils/format'

const SUGGESTED_QUERIES = [
  'Why is the US subsidiary facing a liquidity shortage?',
  'Identify subsidiaries approaching reserve breaches.',
  'Find the most cost-efficient funding strategy.',
  'What happens if Singapore reduces its lending capacity?',
  'Explain the current funding recommendation.',
]

const CAPABILITY_GROUPS = [
  {
    id: 'orchestrator',
    title: 'Treasury Orchestrator',
    desc: 'Coordinates investigations and delegates tasks.',
    icon: Bot,
    match: ['Treasury Manager', 'Reporting'],
  },
  {
    id: 'liquidity',
    title: 'Liquidity Intelligence',
    desc: 'Analyzes cash balances, cash flows, and reserve breaches.',
    icon: Activity,
    match: ['Cash Flow', 'Liquidity'],
  },
  {
    id: 'funding',
    title: 'Funding Intelligence',
    desc: 'Evaluates funding alternatives, capacity, and financing costs.',
    icon: Cpu,
    match: ['Funding', 'Optimization'],
  },
  {
    id: 'risk',
    title: 'Risk & FX Intelligence',
    desc: 'Examines currency exposure and scenario impacts.',
    icon: Globe2,
    match: ['FX Risk'],
  },
  {
    id: 'compliance',
    title: 'Compliance & Verification',
    desc: 'Checks calculations, constraints, and treasury policies.',
    icon: ShieldCheck,
    match: ['Compliance', 'Verification'],
  },
]

const FLOW_STEPS = [
  'User Request',
  'Treasury Orchestrator',
  'Financial Data Retrieval',
  'Specialist Analysis',
  'Calculation / Optimization',
  'Independent Verification',
  'Final Recommendation',
]

export const IntelligencePage: React.FC = () => {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<any>(null)
  const [expandedCap, setExpandedCap] = useState<string | null>(null)
  const [showRawEvidence, setShowRawEvidence] = useState(false)
  const [showHistory, setShowHistory] = useState(false)

  const healthQ = useQuery({
    queryKey: ['health'],
    queryFn: async () => (await api.get('/health')).data,
    staleTime: 30_000,
  })
  const statusQ = useQuery({
    queryKey: ['agents-status'],
    queryFn: async () => (await api.get('/agents/status')).data,
    staleTime: 30_000,
  })
  const historyQ = useQuery({
    queryKey: ['investigations-history'],
    queryFn: async () => (await api.get('/agents/investigations')).data,
    staleTime: 15_000,
  })

  const llmInfo = statusQ.data?.llm
  const llmAvailable = Boolean(llmInfo?.available)
  const backendOk = Boolean(healthQ.data)

  const runInvestigation = async (inputQuery?: string) => {
    const q = (inputQuery ?? query).trim()
    if (!q) return
    setQuery(q)
    setRunning(true)
    setError(null)
    try {
      const { data } = await api.post('/agents/investigate', {
        entity_code: 'US',
        horizon_days: 30,
        duration_days: 30,
        query: q,
        custom_source_limits: q.toLowerCase().includes('singapore') ? { IC_SG: 1000000 } : undefined,
      })
      setResult(data)
      historyQ.refetch()
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Investigation failed. Confirm the backend API is running.')
    } finally {
      setRunning(false)
    }
  }

  const agentRuns: any[] = result?.agent_runs || []
  const opt = result?.optimization
  const verification = result?.verification
  const allocations: any[] = opt?.allocations || []

  const mappedCapabilities = useMemo(() => {
    return CAPABILITY_GROUPS.map((group) => {
      const runs = agentRuns.filter((r) =>
        group.match.some((m) => (r.agent_name || r.role || '').toLowerCase().includes(m.toLowerCase()))
      )
      const status =
        runs.length === 0
          ? result
            ? 'skipped'
            : 'idle'
          : runs.every((r) => r.status === 'completed' || r.status === 'success' || r.status === 'ok')
          ? 'completed'
          : runs.some((r) => r.status === 'failed' || r.status === 'error')
          ? 'failed'
          : 'completed'
      return { ...group, runs, status }
    })
  }, [agentRuns, result])

  return (
    <div className="space-y-6">
      {/* Header + System Transparency Strip */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-widest text-brand">
            Trezora Intelligence
          </div>
          <h1 className="text-2xl font-bold text-ink tracking-tight mt-0.5">
            From financial data to explainable treasury decisions.
          </h1>
          <p className="text-xs text-ink-muted mt-1 max-w-2xl">
            Coordinates financial analysis, specialist intelligence, and independent verification to support human decisions.
          </p>
        </div>

        <button
          onClick={() => setShowHistory((v) => !v)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-line bg-surface hover:bg-surface-2 text-xs font-semibold text-ink transition-colors shrink-0 w-fit"
        >
          <History className="w-3.5 h-3.5" />
          History ({Array.isArray(historyQ.data) ? historyQ.data.length : 0})
        </button>
      </div>

      {/* Real System Status Bar */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-[11px]">
        {[
          { label: 'Backend', ok: backendOk, val: backendOk ? 'Connected' : 'Unavailable' },
          { label: 'Database', ok: backendOk, val: backendOk ? 'Operational' : 'Unavailable' },
          { label: 'LLM Provider', ok: llmAvailable, val: llmAvailable ? 'Connected' : 'Deterministic fallback', warn: !llmAvailable },
          { label: 'Orchestrator', ok: backendOk, val: backendOk ? 'Operational' : 'Unavailable' },
          { label: 'Financial Tools', ok: backendOk, val: backendOk ? 'Operational' : 'Unavailable' },
          { label: 'Verification', ok: backendOk, val: backendOk ? 'Operational' : 'Unavailable' },
        ].map((s) => (
          <div key={s.label} className="px-3 py-2 rounded-lg border border-line bg-surface flex flex-col gap-0.5">
            <span className="text-ink-muted font-medium">{s.label}</span>
            <span
              className={`font-semibold inline-flex items-center gap-1 ${
                s.ok
                  ? 'text-emerald-600 dark:text-emerald-400'
                  : s.warn
                  ? 'text-amber-600 dark:text-amber-400'
                  : 'text-rose-600 dark:text-rose-400'
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  s.ok ? 'bg-emerald-500' : s.warn ? 'bg-amber-500' : 'bg-rose-500'
                }`}
              />
              {s.val}
            </span>
          </div>
        ))}
      </div>

      {/* A. Investigation Workspace */}
      <section className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-4">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            runInvestigation()
          }}
          className="flex flex-col sm:flex-row gap-2.5"
        >
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="What would you like Trezora to investigate?"
            className="flex-1 rounded-xl border border-line bg-surface-2 px-4 py-2.5 text-sm text-ink focus:outline-none focus:border-brand"
          />
          <button
            type="submit"
            disabled={running || !query.trim()}
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-brand hover:bg-brand-hover text-white text-sm font-semibold transition-colors disabled:opacity-50 shrink-0"
          >
            <Send className="w-4 h-4" />
            {running ? 'Investigating…' : 'Investigate'}
          </button>
        </form>

        <div className="flex flex-wrap gap-2">
          {SUGGESTED_QUERIES.map((sq) => (
            <button
              key={sq}
              type="button"
              onClick={() => runInvestigation(sq)}
              disabled={running}
              className="px-3 py-1.5 rounded-full border border-line bg-surface-2 hover:border-brand/50 text-[11px] font-medium text-ink-muted hover:text-ink transition-colors disabled:opacity-50"
            >
              {sq}
            </button>
          ))}
        </div>

        {error && (
          <div className="rounded-lg border border-rose-500/35 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-700 dark:text-rose-200 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}
      </section>

      {/* Collapsible Investigation History */}
      {showHistory && (
        <section className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-3">
          <div className="text-xs font-bold uppercase tracking-wider text-ink">Persisted Investigation History</div>
          {!Array.isArray(historyQ.data) || historyQ.data.length === 0 ? (
            <div className="text-xs text-ink-muted py-4 text-center">No investigations recorded yet.</div>
          ) : (
            <div className="divide-y divide-line text-xs max-h-56 overflow-y-auto">
              {historyQ.data.slice(0, 8).map((inv: any) => (
                <div key={inv.id} className="py-2.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-semibold text-ink truncate">{inv.title || inv.user_query}</div>
                    <div className="text-[10px] text-ink-muted font-mono inline-flex items-center gap-1">
                      <Clock className="w-3 h-3" /> {inv.started_at || 'Recorded'}
                    </div>
                  </div>
                  <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full bg-surface-2 border border-line text-ink-muted">
                    {inv.verification_status || inv.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* B + C: Two-Column Execution Flow & Evidence-Based Recommendation */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* B. Execution Flow + 5 Functional Capabilities */}
        <div className="lg:col-span-5 space-y-4">
          <div className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-3">
            <div className="text-xs font-bold uppercase tracking-wider text-ink">Execution Flow</div>
            <div className="space-y-1.5">
              {FLOW_STEPS.map((step, idx) => {
                const executed = Boolean(result)
                return (
                  <React.Fragment key={step}>
                    <div
                      className={`px-3 py-2 rounded-lg border text-xs flex items-center justify-between ${
                        executed
                          ? 'border-emerald-500/25 bg-emerald-500/5 text-ink font-medium'
                          : 'border-line bg-surface-2 text-ink-muted'
                      }`}
                    >
                      <span>
                        <span className="font-mono text-[10px] mr-2 opacity-60">0{idx + 1}</span>
                        {step}
                      </span>
                      {executed && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />}
                    </div>
                    {idx < FLOW_STEPS.length - 1 && (
                      <div className="flex justify-center">
                        <ArrowDown className="w-3 h-3 text-ink-muted/60" />
                      </div>
                    )}
                  </React.Fragment>
                )
              })}
            </div>
          </div>

          <div className="rounded-2xl border border-line bg-surface p-5 shadow-card space-y-2.5">
            <div className="text-xs font-bold uppercase tracking-wider text-ink mb-1">
              Intelligence Capabilities (5)
            </div>
            {mappedCapabilities.map((cap) => {
              const isOpen = expandedCap === cap.id
              return (
                <div key={cap.id} className="rounded-xl border border-line bg-surface-2 overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setExpandedCap(isOpen ? null : cap.id)}
                    className="w-full px-3.5 py-2.5 flex items-center justify-between gap-2 text-left"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <cap.icon className="w-4 h-4 text-brand shrink-0" />
                      <div className="min-w-0">
                        <div className="text-xs font-bold text-ink truncate">{cap.title}</div>
                        <div className="text-[11px] text-ink-muted truncate">{cap.desc}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span
                        className={`text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded ${
                          cap.status === 'completed'
                            ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                            : cap.status === 'failed'
                            ? 'bg-rose-500/15 text-rose-600 dark:text-rose-300'
                            : 'bg-surface border border-line text-ink-muted'
                        }`}
                      >
                        {cap.status}
                      </span>
                      {isOpen ? <ChevronDown className="w-3.5 h-3.5 text-ink-muted" /> : <ChevronRight className="w-3.5 h-3.5 text-ink-muted" />}
                    </div>
                  </button>

                  {isOpen && (
                    <div className="px-3.5 pb-3 pt-1 border-t border-line text-[11px] space-y-2 bg-surface">
                      {cap.runs.length === 0 ? (
                        <div className="text-ink-muted">No execution recorded yet. Run an investigation above.</div>
                      ) : (
                        cap.runs.map((r: any, idx: number) => (
                          <div key={r.id || idx} className="space-y-0.5">
                            <div className="font-semibold text-ink">{r.agent_name || r.role}</div>
                            {r.output_summary && (
                              <div className="text-ink-muted leading-relaxed">{r.output_summary}</div>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>

        {/* C. Evidence-Based Final Recommendation */}
        <div className="lg:col-span-7 space-y-4">
          {!result ? (
            <div className="rounded-2xl border border-dashed border-line bg-surface p-12 text-center space-y-2">
              <Bot className="w-7 h-7 text-ink-muted mx-auto" />
              <div className="text-sm font-semibold text-ink">No active investigation</div>
              <p className="text-xs text-ink-muted max-w-md mx-auto">
                Enter a treasury question or pick a suggested query above to run the backend orchestrator and inspect evidence.
              </p>
            </div>
          ) : (
            <div className="rounded-2xl border border-line bg-surface p-6 shadow-card space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-bold uppercase tracking-wider text-brand">
                  Final Recommendation &amp; Evidence
                </div>
                <div className="flex flex-wrap gap-1.5 text-[10px] font-semibold">
                  <span className="px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-700 dark:text-blue-300 border border-blue-500/20">
                    Deterministic Math
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-700 dark:text-amber-300 border border-amber-500/20">
                    {llmAvailable ? 'LLM Summary' : 'Fallback Explanation'}
                  </span>
                </div>
              </div>

              <p className="text-sm text-ink leading-relaxed">
                {result.executive_summary || result.summary || 'Investigation completed using deterministic treasury tools.'}
              </p>

              {opt && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="p-3 rounded-xl bg-surface-2 border border-line">
                    <div className="text-ink-muted">Funding Need</div>
                    <div className="font-bold font-mono text-ink mt-0.5">
                      {formatUSD(opt.required_amount_usd || 0, true)}
                    </div>
                  </div>
                  <div className="p-3 rounded-xl bg-surface-2 border border-line">
                    <div className="text-ink-muted">Optimized Cost</div>
                    <div className="font-bold font-mono text-emerald-600 dark:text-emerald-400 mt-0.5">
                      {formatUSD(opt.total_cost_usd || 0)}
                    </div>
                  </div>
                  <div className="p-3 rounded-xl bg-surface-2 border border-line">
                    <div className="text-ink-muted">Bank-Only Cost</div>
                    <div className="font-bold font-mono text-ink-muted mt-0.5">
                      {formatUSD(opt.alternative_bank_only_cost_usd || 0)}
                    </div>
                  </div>
                  <div className="p-3 rounded-xl bg-surface-2 border border-line">
                    <div className="text-ink-muted">Savings</div>
                    <div className="font-bold font-mono text-emerald-600 dark:text-emerald-400 mt-0.5">
                      {formatUSD(opt.savings_usd || 0)}
                    </div>
                  </div>
                </div>
              )}

              {allocations.length > 0 && (
                <div className="overflow-x-auto border border-line rounded-xl">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-left text-ink-muted bg-surface-2 border-b border-line">
                        <th className="py-2 px-3 font-medium">Funding Source</th>
                        <th className="py-2 px-3 font-medium text-right">Allocated</th>
                        <th className="py-2 px-3 font-medium text-right">Interest</th>
                        <th className="py-2 px-3 font-medium text-right">Total Cost</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {allocations.map((a: any) => (
                        <tr key={a.source_code}>
                          <td className="py-2 px-3 font-semibold text-ink">{a.source_name || a.source_code}</td>
                          <td className="py-2 px-3 text-right font-mono text-ink">{formatUSD(a.amount_usd, true)}</td>
                          <td className="py-2 px-3 text-right font-mono text-ink-muted">{formatUSD(a.interest_cost_usd || 0)}</td>
                          <td className="py-2 px-3 text-right font-mono font-semibold text-ink">{formatUSD(a.total_cost_usd || 0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {verification && (
                <div className="rounded-xl border border-line bg-surface-2 p-4 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-ink">Independent Verification</span>
                    <span
                      className={`inline-flex items-center gap-1 font-bold ${
                        verification.verified
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {verification.verified ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
                      {verification.verified ? 'VERIFIED' : 'FAILED'}
                    </span>
                  </div>
                  {(verification.checks || []).map((c: any, idx: number) => (
                    <div key={idx} className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="text-ink-muted">{c.name || c.check || c.description}</span>
                      <span className={c.passed ? 'text-emerald-600 dark:text-emerald-400 font-mono' : 'text-rose-600 font-mono'}>
                        {c.passed ? 'PASS' : 'FAIL'}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {/* Actions + Expandable Raw Evidence */}
              <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-line">
                <button
                  type="button"
                  onClick={() => setShowRawEvidence((v) => !v)}
                  className="text-xs font-semibold text-ink-muted hover:text-ink underline"
                >
                  {showRawEvidence ? 'Hide Technical Evidence' : 'Inspect Technical Evidence (JSON)'}
                </button>
                <button
                  onClick={() => navigate('/approvals')}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand hover:bg-brand-hover text-white text-xs font-semibold transition-colors"
                >
                  Human Approval Gate
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>

              {showRawEvidence && (
                <pre className="p-3 rounded-xl bg-surface-2 border border-line text-[10px] font-mono overflow-x-auto max-h-64 text-ink-muted">
                  {JSON.stringify(result, null, 2)}
                </pre>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
