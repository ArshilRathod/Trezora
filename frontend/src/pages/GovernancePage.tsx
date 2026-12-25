import React, { useState } from 'react'
import { History, ShieldCheck } from 'lucide-react'
import { CompliancePage } from './CompliancePage'
import { AuditTrailPage } from './AuditTrailPage'

type GovernanceTab = 'compliance' | 'audit'

export const GovernancePage: React.FC<{ initialTab?: GovernanceTab }> = ({ initialTab = 'compliance' }) => {
  const [tab, setTab] = useState<GovernanceTab>(initialTab)

  const tabs: { id: GovernanceTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: 'compliance', label: 'Compliance & Policies', icon: ShieldCheck },
    { id: 'audit', label: 'Audit Trail', icon: History },
  ]

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-line pb-3">
        <div>
          <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-brand">
            <ShieldCheck className="w-3.5 h-3.5" />
            Control &amp; Governance
          </div>
          <h1 className="text-xl font-bold text-ink tracking-tight mt-0.5">Compliance &amp; Audit</h1>
          <p className="text-xs text-ink-muted mt-0.5">
            Policy validation, evidence tracking, and append-only audit records. All actions are simulations — no live fund movement.
          </p>
        </div>

        <div className="inline-flex rounded-xl border border-line bg-surface-2 p-1 shrink-0">
          {tabs.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                tab === id
                  ? 'bg-surface text-brand shadow-sm border border-line'
                  : 'text-ink-muted hover:text-ink border border-transparent'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {tab === 'compliance' ? <CompliancePage /> : <AuditTrailPage />}
    </div>
  )
}
