import React from 'react'

export default function StatusBadge({ status, size = 'sm' }) {
  const styles = {
    Weak: 'bg-rose-50 text-rose-700 border-rose-200 ring-rose-500/20',
    Medium: 'bg-amber-50 text-amber-700 border-amber-200 ring-amber-500/20',
    Strong: 'bg-emerald-50 text-emerald-700 border-emerald-200 ring-emerald-500/20',
    Checkpoint: 'bg-indigo-50 text-indigo-700 border-indigo-200 ring-indigo-500/20',
  }
  const dots = {
    Weak: 'bg-rose-500',
    Medium: 'bg-amber-500',
    Strong: 'bg-emerald-500',
    Checkpoint: 'bg-indigo-500',
  }
  const pad = size === 'lg' ? 'px-3 py-1 text-xs' : 'px-2.5 py-0.5 text-xs'

  return (
    <span
      className={`inline-flex items-center gap-1.5 font-semibold rounded-full border ${pad} ${
        styles[status] || 'bg-slate-100 text-slate-700 border-slate-200'
      }`}
    >
      <span className={`w-2 h-2 rounded-full ${dots[status] || 'bg-slate-400'}`} />
      {status}
    </span>
  )
}
