import React from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  TrendingUp,
  PlayCircle,
  MessageSquareText,
  FileText,
  Stethoscope,
  ArrowRight,
} from 'lucide-react'
import StatusBadge from '../components/StatusBadge'

export default function GapReport({
  gapReport,
  onStartQuizForTopic,
  onOpenChat,
  onNavigate,
}) {
  const summary = gapReport?.summary || {
    total_topics: 0,
    weak_count: 0,
    medium_count: 0,
    strong_count: 0,
    overall_readiness_pct: 0,
    submitted_attempts: 0,
  }
  const topics = gapReport?.topics || []

  const borderAccent = {
    Weak: 'border-l-4 border-l-rose-500',
    Medium: 'border-l-4 border-l-amber-500',
    Strong: 'border-l-4 border-l-emerald-500',
  }

  const barColor = {
    Weak: 'bg-rose-500',
    Medium: 'bg-amber-500',
    Strong: 'bg-emerald-500',
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-indigo-600 mb-1">
            <Stethoscope className="w-3.5 h-3.5" /> Core Diagnostic Output
          </div>
          <h1 className="text-2xl font-extrabold text-slate-900">
            4. Knowledge Gap Report
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Topics are classified into Weak (&lt;50%), Medium (50–79%), and Strong (&ge;80%) using your latest grounded quiz evidence and past-paper weightage.
          </p>
        </div>

        <button
          onClick={() => onNavigate('plan')}
          className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm inline-flex items-center gap-1.5"
        >
          Open Prioritized Revision Plan <ArrowRight className="w-4 h-4" />
        </button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card-surface p-5">
          <div className="text-xs font-semibold text-slate-500">Exam Readiness</div>
          <div className="text-3xl font-extrabold text-slate-900 mt-1">
            {summary.overall_readiness_pct}%
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Across {summary.submitted_attempts} diagnostic attempt(s)
          </div>
        </div>

        <div className="card-surface p-5 bg-rose-50/40 border-rose-200">
          <div className="text-xs font-bold text-rose-700 flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-rose-500" /> Weak Topics (Urgent)
          </div>
          <div className="text-3xl font-extrabold text-rose-700 mt-1">
            {summary.weak_count}
          </div>
          <div className="text-[11px] text-rose-600 mt-1">Accuracy &lt; 50% or untested</div>
        </div>

        <div className="card-surface p-5 bg-amber-50/40 border-amber-200">
          <div className="text-xs font-bold text-amber-700 flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Medium Topics
          </div>
          <div className="text-3xl font-extrabold text-amber-700 mt-1">
            {summary.medium_count}
          </div>
          <div className="text-[11px] text-amber-600 mt-1">Accuracy 50% – 79%</div>
        </div>

        <div className="card-surface p-5 bg-emerald-50/40 border-emerald-200">
          <div className="text-xs font-bold text-emerald-700 flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Strong Topics
          </div>
          <div className="text-3xl font-extrabold text-emerald-700 mt-1">
            {summary.strong_count}
          </div>
          <div className="text-[11px] text-emerald-600 mt-1">Mastery &ge; 80%</div>
        </div>
      </div>

      {topics.length === 0 ? (
        <div className="card-surface p-10 text-center text-sm text-slate-500">
          No topics diagnosed yet. Upload your syllabus and run a diagnostic quiz first.
        </div>
      ) : (
        <div className="space-y-4">
          {topics.map((t) => (
            <div
              key={t.topic_id}
              className={`card-surface p-6 ${borderAccent[t.status] || ''}`}
            >
              <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
                <div className="space-y-2.5 flex-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <StatusBadge status={t.status} size="lg" />
                    <h3 className="text-base font-extrabold text-slate-900">
                      {t.topic_name}
                    </h3>
                    {t.delta_pct !== null && t.delta_pct !== undefined && (
                      <span
                        className={`inline-flex items-center gap-1 text-xs font-bold px-2 py-0.5 rounded-md ${
                          t.delta_pct >= 0
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-rose-50 text-rose-700'
                        }`}
                      >
                        <TrendingUp className="w-3.5 h-3.5" />
                        {t.delta_pct >= 0 ? `+${t.delta_pct}%` : `${t.delta_pct}%`} vs prev
                      </span>
                    )}
                    <span className="text-xs font-mono text-slate-500 bg-slate-100 px-2.5 py-0.5 rounded-md">
                      Priority Score: {t.priority_score}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
                    <span>
                      Latest Score:{' '}
                      <strong className="text-slate-900">
                        {t.attempted ? `${t.accuracy_pct}% (${t.correct}/${t.total})` : 'Not Attempted'}
                      </strong>
                    </span>
                    <span>
                      Exam Weightage:{' '}
                      <strong className="text-slate-900">
                        {t.exam_weightage}% ({t.past_paper_frequency} past Qs)
                      </strong>
                    </span>
                  </div>

                  <div className="w-full max-w-lg bg-slate-100 rounded-full h-2.5 overflow-hidden">
                    <div
                      className={`h-2.5 rounded-full transition-all ${barColor[t.status] || 'bg-slate-400'}`}
                      style={{ width: `${t.attempted ? Math.max(4, t.accuracy_pct) : 4}%` }}
                    />
                  </div>

                  <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 flex items-start gap-2.5">
                    {t.status === 'Weak' ? (
                      <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
                    ) : t.status === 'Strong' ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                    ) : (
                      <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                    )}
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                        Study Doctor Diagnosis
                      </div>
                      <p className="text-xs text-slate-800 leading-relaxed mt-0.5">
                        {t.diagnostic_reason}
                      </p>
                    </div>
                  </div>

                  {t.recommended_sources && t.recommended_sources.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <span className="text-[11px] font-semibold text-slate-500">
                        Cited Sections to Review:
                      </span>
                      {t.recommended_sources.map((src, idx) => (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-indigo-50 text-indigo-700 text-[11px] font-medium"
                        >
                          <FileText className="w-3 h-3" /> {src}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex sm:flex-row lg:flex-col gap-2 shrink-0">
                  <button
                    onClick={() => onStartQuizForTopic(t.topic_id)}
                    className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold inline-flex items-center justify-center gap-1.5"
                  >
                    <PlayCircle className="w-3.5 h-3.5" />
                    {t.status === 'Weak' ? 'Re-Test Weak Spot' : 'Quiz This Topic'}
                  </button>
                  <button
                    onClick={() => onOpenChat(t.topic_name)}
                    className="px-3.5 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold inline-flex items-center justify-center gap-1.5"
                  >
                    <MessageSquareText className="w-3.5 h-3.5 text-indigo-600" />
                    Explain From Notes
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
