import React, { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, Save } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../services/api'
import { Badge, Card, MetricCard } from '../components/ui'
import { formatDateTime, formatUSD } from '../utils/format'

export const ScenarioLabPage: React.FC = () => {
  const qc = useQueryClient()
  const [entityCode, setEntityCode] = useState('US')
  const [name, setName] = useState('SG Limit Halved ($2M → $1M)')
  const [sgLimit, setSgLimit] = useState(1000000)
  const [ukLimit, setUkLimit] = useState(2000000)
  const [bankRatePct, setBankRatePct] = useState(7.0)
  const [supplierShift, setSupplierShift] = useState(0)
  const [paymentDelayDays, setPaymentDelayDays] = useState(0)
  const [minReserve, setMinReserve] = useState(1000000)
  const [fxStress, setFxStress] = useState(1.46)
  const [durationDays] = useState(30)
  const [result, setResult] = useState<any>(null)

  const entitiesQ = useQuery({ queryKey: ['entities'], queryFn: async () => (await api.get('/entities')).data })
  const savedQ = useQuery({ queryKey: ['scenarios'], queryFn: async () => (await api.get('/scenarios')).data })

  const runMut = useMutation({
    mutationFn: async (args: { save: boolean; overrides?: any }) => {
      const o = args.overrides || {}
      return (await api.post('/scenarios/run', {
        name: o.name ?? name,
        description: `Entity ${o.entityCode ?? entityCode}, SG ${formatUSD(o.sgLimit ?? sgLimit, true)}, UK ${formatUSD(o.ukLimit ?? ukLimit, true)}, Bank ${o.bankRatePct ?? bankRatePct}%, Delay ${o.paymentDelayDays ?? paymentDelayDays}d`,
        entity_code: o.entityCode ?? entityCode,
        duration_days: durationDays,
        min_reserve_usd: o.minReserve ?? minReserve,
        cash_flow_delta_usd: o.supplierShift ?? supplierShift,
        payment_delay_days: o.paymentDelayDays ?? paymentDelayDays,
        source_limits: { IC_SG: o.sgLimit ?? sgLimit, IC_UK: o.ukLimit ?? ukLimit },
        source_rates: { EXT_BANK: (o.bankRatePct ?? bankRatePct) / 100 },
        fx_stress_rate: o.fxStress ?? fxStress,
        save: args.save,
      })).data
    },
    onSuccess: (d) => {
      setResult(d)
      qc.invalidateQueries({ queryKey: ['scenarios'] })
    },
  })

  // Auto-run default comparison on mount so the page is immediately informative
  useEffect(() => {
    if (!result && !runMut.isPending) {
      runMut.mutate({ save: false })
    }
  }, [])

  const applyPreset = (preset: 'sg_half' | 'bank_spike' | 'supplier_shock') => {
    if (preset === 'sg_half') {
      const o = { name: 'SG Limit Halved ($2M → $1M)', sgLimit: 1000000, ukLimit: 2000000, bankRatePct: 7.0, supplierShift: 0, paymentDelayDays: 0, minReserve: 1000000, fxStress: 1.46 }
      setName(o.name); setSgLimit(o.sgLimit); setUkLimit(o.ukLimit); setBankRatePct(o.bankRatePct); setSupplierShift(0); setPaymentDelayDays(0); setMinReserve(o.minReserve); setFxStress(o.fxStress)
      runMut.mutate({ save: false, overrides: o })
    } else if (preset === 'bank_spike') {
      const o = { name: 'Bank Rate Spike (9.5%) + SG $1M', sgLimit: 1000000, ukLimit: 2000000, bankRatePct: 9.5, supplierShift: 0, paymentDelayDays: 0, minReserve: 1000000, fxStress: 1.46 }
      setName(o.name); setSgLimit(o.sgLimit); setUkLimit(o.ukLimit); setBankRatePct(o.bankRatePct); setSupplierShift(0); setPaymentDelayDays(0); setMinReserve(o.minReserve); setFxStress(o.fxStress)
      runMut.mutate({ save: false, overrides: o })
    } else {
      const o = { name: 'Supplier Outflow +$1M Shock', sgLimit: 2000000, ukLimit: 2000000, bankRatePct: 7.0, supplierShift: -1000000, paymentDelayDays: 0, minReserve: 1000000, fxStress: 1.46 }
      setName(o.name); setSgLimit(o.sgLimit); setUkLimit(o.ukLimit); setBankRatePct(o.bankRatePct); setSupplierShift(o.supplierShift); setPaymentDelayDays(0); setMinReserve(o.minReserve); setFxStress(o.fxStress)
      runMut.mutate({ save: false, overrides: o })
    }
  }

  const compareChart = result
    ? (result.baseline.optimization.allocations || []).map((b: any) => {
        const mod = (result.modified.optimization.allocations || []).find((m: any) => m.source_code === b.source_code)
        return {
          source: b.source_code,
          Baseline: b.allocated_amount_usd,
          Modified: mod ? mod.allocated_amount_usd : 0,
        }
      })
    : []

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Scenario Simulation Lab</h1>
          <p className="text-xs text-slate-400 mt-0.5">Interactive what-if modeling: re-forecasts liquidity, re-runs OR-Tools optimizer, and validates every delta.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={() => runMut.mutate({ save: false })} disabled={runMut.isPending} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-medium">
            <Play className="w-3.5 h-3.5" /> Simulate
          </button>
          <button onClick={() => runMut.mutate({ save: true })} disabled={runMut.isPending} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-750 border border-slate-700 text-xs font-medium text-slate-200">
            <Save className="w-3.5 h-3.5" /> Simulate & Save
          </button>
        </div>
      </div>

      {/* Quick Presets for effortless demo */}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="text-slate-400 mr-1">Quick Demos:</span>
        <button onClick={() => applyPreset('sg_half')} className="px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-500/35 hover:bg-amber-500/25 text-amber-200">
          SG Halved ($2M → $1M)
        </button>
        <button onClick={() => applyPreset('bank_spike')} className="px-2.5 py-1 rounded-lg bg-navy-850 border border-slate-700 hover:bg-navy-800 text-slate-200">
          Bank Rate Spike (9.5%)
        </button>
        <button onClick={() => applyPreset('supplier_shock')} className="px-2.5 py-1 rounded-lg bg-navy-850 border border-slate-700 hover:bg-navy-800 text-slate-200">
          Supplier +$1M Shock
        </button>
      </div>

      <Card title="Scenario Parameters" subtitle="Adjust caps, interest rates, payment dates, or FX shocks and compare against baseline">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs">
          <div className="col-span-2">
            <label className="text-[10px] text-slate-400 uppercase">Scenario Name</label>
            <input value={name} onChange={(e) => setName(e.target.value)} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5" />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 uppercase">Entity</label>
            <select value={entityCode} onChange={(e) => setEntityCode(e.target.value)} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5">
              {(entitiesQ.data || [{ code: 'US', name: 'US' }]).map((e: any) => (
                <option key={e.code} value={e.code}>{e.code} — {e.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-[10px] text-slate-400 uppercase">Payment Delay (Days)</label>
            <input type="number" min={-3} max={14} value={paymentDelayDays} onChange={(e) => setPaymentDelayDays(Number(e.target.value))} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono" />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 uppercase">SG Lending Cap (USD)</label>
            <input type="number" step={250000} value={sgLimit} onChange={(e) => setSgLimit(Number(e.target.value))} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono text-amber-300" />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 uppercase">UK Lending Cap (USD)</label>
            <input type="number" step={250000} value={ukLimit} onChange={(e) => setUkLimit(Number(e.target.value))} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono" />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 uppercase">External Bank APR (%)</label>
            <input type="number" step={0.25} value={bankRatePct} onChange={(e) => setBankRatePct(Number(e.target.value))} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono" />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 uppercase">Supplier Shift (USD)</label>
            <input type="number" step={250000} value={supplierShift} onChange={(e) => setSupplierShift(Number(e.target.value))} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono" />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 uppercase">Min Reserve (USD)</label>
            <input type="number" step={250000} value={minReserve} onChange={(e) => setMinReserve(Number(e.target.value))} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono" />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 uppercase">USD/SGD Stress Rate</label>
            <input type="number" step={0.01} value={fxStress} onChange={(e) => setFxStress(Number(e.target.value))} className="mt-1 w-full bg-navy-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono" />
          </div>
        </div>
      </Card>

      {result && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
            <MetricCard label="Baseline Cost" value={formatUSD(result.baseline.optimization.total_cost_usd)} />
            <MetricCard label="Modified Cost" value={formatUSD(result.modified.optimization.total_cost_usd)} tone="amber" />
            <MetricCard
              label="Cost Impact vs Baseline"
              value={`${result.comparison.cost_diff_vs_baseline_usd >= 0 ? '+' : ''}${formatUSD(result.comparison.cost_diff_vs_baseline_usd)}`}
              tone={result.comparison.cost_diff_vs_baseline_usd > 0 ? 'rose' : 'emerald'}
            />
            <MetricCard
              label="Scenario Risk Level"
              value={result.comparison.risk_level.toUpperCase()}
              subtext={`Req funding delta: ${formatUSD(result.comparison.required_funding_diff_usd, true)}`}
              tone={result.comparison.risk_level === 'critical' || result.comparison.risk_level === 'high' ? 'rose' : 'amber'}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card title="Baseline vs Modified Allocation" subtitle={result.comparison.explanation}>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={compareChart}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="source" stroke="#64748b" fontSize={11} />
                    <YAxis tickFormatter={(v) => `$${(v / 1e6).toFixed(1)}M`} stroke="#64748b" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: '#0e1629', borderColor: '#334155', fontSize: '12px' }} formatter={(v: any) => formatUSD(Number(v))} />
                    <Legend wrapperStyle={{ fontSize: '11px' }} />
                    <Bar dataKey="Baseline" fill="#475569" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Modified" fill="#14b8a6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Impact Breakdown Summary" subtitle="Authoritative Python Decimal delta">
              <div className="space-y-3 text-xs">
                <div className="p-3 rounded-lg bg-navy-900 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">Baseline Required Funding</span>
                  <span className="font-mono text-slate-200">{formatUSD(result.baseline.forecast.required_funding_usd)}</span>
                </div>
                <div className="p-3 rounded-lg bg-navy-900 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">Modified Required Funding</span>
                  <span className="font-mono text-teal-300 font-semibold">{formatUSD(result.modified.forecast.required_funding_usd)}</span>
                </div>
                <div className="p-3 rounded-lg bg-navy-900 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">Modified Feasibility</span>
                  <Badge label={result.modified.optimization.feasibility_status} />
                </div>
                <div className="p-3 rounded-lg bg-navy-900 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">FX Stress Impact (USD 3.5M @ {fxStress})</span>
                  <span className="font-mono text-amber-300">
                    {result.modified.fx_stress.absolute_difference >= 0 ? '+' : ''}{result.modified.fx_stress.absolute_difference.toLocaleString()} SGD ({result.modified.fx_stress.percentage_difference.toFixed(2)}%)
                  </span>
                </div>
              </div>
            </Card>
          </div>
        </>
      )}

      <Card title="Saved Scenarios" subtitle="Click any scenario to load parameters">
        {(savedQ.data || []).length === 0 ? (
          <div className="text-xs text-slate-400 py-4 text-center">No scenarios saved yet. Click <strong>Simulate & Save</strong> to persist one.</div>
        ) : (
          <div className="space-y-2">
            {savedQ.data.map((s: any) => (
              <div
                key={s.id}
                onClick={() => {
                  const p = s.parameters || {}
                  setName(s.name)
                  if (p.entity_code) setEntityCode(p.entity_code)
                  if (p.source_limits?.IC_SG !== undefined) setSgLimit(p.source_limits.IC_SG)
                  if (p.source_limits?.IC_UK !== undefined) setUkLimit(p.source_limits.IC_UK)
                  if (p.fx_stress_rate !== undefined) setFxStress(p.fx_stress_rate)
                  if (p.min_reserve_usd !== undefined) setMinReserve(p.min_reserve_usd)
                  if (p.payment_delay_days !== undefined) setPaymentDelayDays(p.payment_delay_days)
                }}
                className="p-3 rounded-lg bg-navy-900/70 border border-slate-800 hover:border-teal-500/40 cursor-pointer flex items-center justify-between gap-3 text-xs"
              >
                <div>
                  <div className="font-semibold text-slate-100">{s.name}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">{s.description} • {formatDateTime(s.created_at)}</div>
                </div>
                {s.latest_result && (
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-slate-200">{formatUSD(s.latest_result.total_funding_cost_usd)}</span>
                    <Badge label={s.latest_result.risk_level} />
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}
