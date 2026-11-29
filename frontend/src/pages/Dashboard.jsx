import React from 'react'
import { TrendingUp, Award, Target, CheckCircle2 } from 'lucide-react'
import StatusBadge from '../components/StatusBadge'

function AccuracyLineChart({ series = [] }) {
  if (!series.length) {
    return (
      <div className="h-52 flex items-center justify-center text-xs text-slate-400">
        Submit at least one quiz attempt to plot your improvement curve.
      </div>
    )
  }

  const W = 640
  const H = 220
  const PAD_X = 48
  const PAD_Y = 26
  const plotW = W - PAD_X * 2
  const plotH = H - PAD_Y * 2

  const points = series.map((pt, idx) => {
    const x =
      series.length === 1
        ? PAD_X + plotW / 2
        : PAD_X + (idx / (series.length - 1)) * plotW
    const y = PAD_Y + plotH - (Math.max(0, Math.min(100, pt.score_pct)) / 100) * plotH
    return { x, y, ...pt }
  })

  const pathD = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`)
    .join(' ')

  const areaD =
    points.length > 1
      ? `${pathD} L ${points[points.length - 1].x.toFixed(1)} ${(PAD_Y + plotH).toFixed(1)} L ${points[0].x.toFixed(1)} ${(PAD_Y + plotH).toFixed(1)} Z`
      : ''

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-56 overflow-visible">
      <defs>
        <linearGradient id="scoreAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#4f46e5" stopOpacity="0.22" />
          <stop offset="100%" stopColor="#4f46e5" stopOpacity="0.01" />
        </linearGradient>
      </defs>

      {[0, 25, 50, 75, 100].map((tick) => {
        const y = PAD_Y + plotH - (tick / 100) * plotH
        return (
          <g key={tick}>
            <line
              x1={PAD_X}
              y1={y}
              x2={W - PAD_X}
              y2={y}
              stroke="#e2e8f0"
              strokeDasharray="4 4"
            />
            <text
              x={PAD_X - 8}
              y={y + 4}
              textAnchor="end"
              className="fill-slate-400 text-[10px] font-mono"
            >
              {tick}%
            </text>
          </g>
        )
      })}

      {/* 80% Mastery threshold line */}
      <line
        x1={PAD_X}
        y1={PAD_Y + plotH * 0.2}
        x2={W - PAD_X}
        y2={PAD_Y + plotH * 0.2}
        stroke="#10b981"
        strokeWidth="1.5"
        strokeDasharray="6 4"
      />
      <text
        x={W - PAD_X}
        y={PAD_Y + plotH * 0.2 - 6}
        textAnchor="end"
        className="fill-emerald-600 text-[10px] font-semibold"
      >
        80% Strong Mastery Target
      </text>

      {areaD && <path d={areaD} fill="url(#scoreAreaGrad)" />}
      {points.length > 1 && (
        <path
          d={pathD}
          fill="none"
          stroke="#4f46e5"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}

      {points.map((p, i) => (
        <g key={i}>
          <circle
            cx={p.x}
            cy={p.y}
            r="6"
            fill="#ffffff"
            stroke="#4f46e5"
            strokeWidth="3"
          />
          <text
            x={p.x}
            y={p.y - 12}
            textAnchor="middle"
            className="fill-slate-900 text-[11px] font-bold"
          >
            {p.score_pct}%
          </text>
          <text
            x={p.x}
            y={H - 4}
            textAnchor="middle"
            className="fill-slate-500 text-[11px] font-medium"
          >
            {p.label}
          </text>
        </g>
      ))}
    </svg>
  )
}

export default function Dashboard({ progress }) {
  const series = progress?.attempt_series || []
  const trajectories = progress?.topic_trajectories || {}
  const gapSummary = progress?.gap_summary || {}
  const snapshot = progress?.topic_snapshot || []
  const improvement = progress?.improvement_pct || 0

  const latestScore = series.length ? series[series.length - 1].score_pct : 0

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-slate-900">
          6. Progress Dashboard & Attempt Trajectories
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Measures tangible improvement across diagnostic re-tests: Upload → Test → Diagnose → Revise → Re-Test.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="card-surface p-5">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Latest Quiz Score</span>
            <Target className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="text-3xl font-extrabold text-slate-900 mt-2">
            {latestScore}%
          </div>
          <div className="text-xs text-slate-500 mt-1">
            {series.length} completed attempt(s)
          </div>
        </div>

        <div className="card-surface p-5">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Net Score Growth</span>
            <TrendingUp className="w-4 h-4 text-emerald-600" />
          </div>
          <div
            className={`text-3xl font-extrabold mt-2 ${
              improvement >= 0 ? 'text-emerald-600' : 'text-rose-600'
            }`}
          >
            {improvement >= 0 ? `+${improvement}%` : `${improvement}%`}
          </div>
          <div className="text-xs text-slate-500 mt-1">
            From Attempt #1 to latest attempt
          </div>
        </div>

        <div className="card-surface p-5">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Topics Mastered (&ge;80%)</span>
            <Award className="w-4 h-4 text-amber-500" />
          </div>
          <div className="text-3xl font-extrabold text-slate-900 mt-2">
            {gapSummary.strong_count || 0} / {gapSummary.total_topics || 0}
          </div>
          <div className="text-xs text-slate-500 mt-1">
            Overall Readiness: {gapSummary.overall_readiness_pct || 0}%
          </div>
        </div>
      </div>

      <div className="card-surface p-6">
        <h2 className="text-sm font-bold text-slate-900 mb-4">
          Overall Diagnostic Score Progression
        </h2>
        <AccuracyLineChart series={series} />
      </div>

      <div className="card-surface overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100">
          <h2 className="text-sm font-bold text-slate-900">
            Topic-by-Topic Attempt Improvement
          </h2>
        </div>
        <div className="divide-y divide-slate-100">
          {snapshot.map((t) => {
            const hist = trajectories[t.topic_name] || []
            return (
              <div
                key={t.topic_id}
                className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <StatusBadge status={t.status} />
                    <span className="text-sm font-bold text-slate-900">
                      {t.topic_name}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500">{t.diagnostic_reason}</p>
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  {hist.length === 0 ? (
                    <span className="text-xs text-slate-400 italic">No attempts yet</span>
                  ) : (
                    hist.map((h, idx) => (
                      <React.Fragment key={idx}>
                        <div className="px-3 py-1.5 rounded-xl bg-slate-100 text-xs font-semibold text-slate-800">
                          {h.attempt_label}:{' '}
                          <span className="font-extrabold">{h.accuracy_pct}%</span>
                        </div>
                        {idx < hist.length - 1 && (
                          <span className="text-slate-400 text-xs font-bold">→</span>
                        )}
                      </React.Fragment>
                    ))
                  )}
                  {t.status === 'Strong' && (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 ml-1" />
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
