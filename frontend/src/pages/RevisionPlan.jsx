import React, { useEffect, useState } from 'react'
import {
  CalendarClock,
  RefreshCw,
  CheckSquare,
  Square,
  FileText,
  Sparkles,
  PlayCircle,
  MessageSquareText,
} from 'lucide-react'
import { api } from '../api'
import StatusBadge from '../components/StatusBadge'

export default function RevisionPlan({
  planData,
  onRefreshPlan,
  onStartQuizForTopic,
  onOpenChat,
  onNavigate,
}) {
  const [days, setDays] = useState(planData?.days_available || 5)
  const [hours, setHours] = useState(planData?.hours_per_day || 2)
  const [generating, setGenerating] = useState(false)
  const [completedTasks, setCompletedTasks] = useState({})
  const [error, setError] = useState('')

  useEffect(() => {
    if (planData) {
      setDays(planData.days_available || 5)
      setHours(planData.hours_per_day || 2)
    }
  }, [planData?.id, planData?.days_available, planData?.hours_per_day])

  const handleRegenerate = async (e) => {
    e.preventDefault()
    setGenerating(true)
    setError('')
    try {
      await api.generateRevisionPlan(Number(days), Number(hours))
      await onRefreshPlan()
    } catch (err) {
      setError(err.message)
    } finally {
      setGenerating(false)
    }
  }

  const toggleTask = (key) => {
    setCompletedTasks((prev) => ({ ...prev, [key]: !prev[key] }))
  }

  const plan = planData?.plan || {}
  const priorityQueue = plan.priority_queue || []
  const schedule = plan.schedule || []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900">
            5. Adaptive Personalized Revision Plan
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Ordered by <code className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">Priority = (1 - Accuracy) × (1 + 0.25 × Exam_Frequency)</code>. Re-testing automatically adapts your timetable.
          </p>
        </div>
      </div>

      <form onSubmit={handleRegenerate} className="card-surface p-5">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-end">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Days Until Exam
            </label>
            <input
              type="number"
              min={1}
              max={60}
              value={days}
              onChange={(e) => setDays(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm font-semibold"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Study Hours Per Day
            </label>
            <input
              type="number"
              min={0.5}
              max={16}
              step={0.5}
              value={hours}
              onChange={(e) => setHours(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm font-semibold"
            />
          </div>
          <button
            type="submit"
            disabled={generating}
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center justify-center gap-2 disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${generating ? 'animate-spin' : ''}`} />
            {generating ? 'Recalculating Schedule...' : `Update Plan (${(Number(days) * Number(hours)).toFixed(1)}h Total)`}
          </button>
        </div>
      </form>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-semibold text-rose-700">
          {error}
        </div>
      )}

      {planData?.diff_summary && (
        <div className="p-4 rounded-2xl bg-indigo-50/80 border border-indigo-200 flex items-start gap-3">
          <Sparkles className="w-5 h-5 text-indigo-600 shrink-0 mt-0.5" />
          <div>
            <div className="text-xs font-bold text-indigo-900">
              Dynamic Plan Adaptation Log
            </div>
            <p className="text-xs text-indigo-800 mt-0.5">{planData.diff_summary}</p>
          </div>
        </div>
      )}

      {priorityQueue.length > 0 && (
        <div className="card-surface p-5">
          <h2 className="text-sm font-bold text-slate-900 mb-3">
            Time Budget Allocation by Priority ({plan.total_hours} hrs)
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
            {priorityQueue.map((item, i) => (
              <div
                key={item.topic_id || i}
                className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <StatusBadge status={item.status} />
                  <span className="text-xs font-extrabold text-indigo-700">
                    {item.allocated_hours} hrs
                  </span>
                </div>
                <div className="text-xs font-bold text-slate-900 line-clamp-2">
                  {item.topic_name}
                </div>
                <div className="text-[11px] text-slate-500">
                  Accuracy: {item.accuracy_pct}% • Priority: {item.priority_score}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="space-y-4">
        {schedule.map((day) => (
          <div key={day.day} className="card-surface overflow-hidden">
            <div className="px-6 py-4 bg-slate-50/80 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="px-3 py-1 rounded-xl bg-slate-900 text-white text-xs font-bold inline-flex items-center gap-1.5">
                  <CalendarClock className="w-3.5 h-3.5" /> {day.label}
                </span>
                <span className="text-xs font-semibold text-slate-700">
                  Focus: {day.focus}
                </span>
              </div>
              <span className="text-xs font-bold text-indigo-700 bg-indigo-50 px-2.5 py-1 rounded-lg">
                {day.total_hours} hrs scheduled
              </span>
            </div>

            <div className="divide-y divide-slate-100">
              {day.tasks.map((task, tIdx) => {
                const key = `d${day.day}-t${tIdx}`
                const checked = Boolean(completedTasks[key])
                return (
                  <div
                    key={key}
                    className={`p-5 flex flex-col sm:flex-row sm:items-start justify-between gap-4 transition ${
                      checked ? 'bg-emerald-50/30 opacity-75' : 'hover:bg-slate-50/50'
                    }`}
                  >
                    <div className="flex items-start gap-3 flex-1">
                      <button
                        type="button"
                        onClick={() => toggleTask(key)}
                        className="mt-0.5 text-slate-400 hover:text-indigo-600"
                      >
                        {checked ? (
                          <CheckSquare className="w-5 h-5 text-emerald-600" />
                        ) : (
                          <Square className="w-5 h-5" />
                        )}
                      </button>
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <StatusBadge status={task.status} />
                          <span
                            className={`text-sm font-bold ${
                              checked ? 'line-through text-slate-500' : 'text-slate-900'
                            }`}
                          >
                            {task.task_title}
                          </span>
                          <span className="text-xs font-mono font-semibold text-slate-600 bg-slate-100 px-2 py-0.5 rounded">
                            {task.hours} hr(s)
                          </span>
                        </div>
                        <p className="text-xs text-slate-600 leading-relaxed">
                          {task.instructions}
                        </p>
                        {task.citations && task.citations.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-0.5">
                            {task.citations.map((c, ci) => (
                              <span
                                key={ci}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 text-[11px] font-medium"
                              >
                                <FileText className="w-3 h-3" /> {c}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {task.status === 'Checkpoint' ? (
                        <button
                          onClick={() => onNavigate('quiz')}
                          className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center gap-1"
                        >
                          <PlayCircle className="w-3.5 h-3.5" /> Run Re-Test
                        </button>
                      ) : (
                        <>
                          <button
                            onClick={() => onOpenChat(task.topic_name)}
                            className="px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-white text-xs font-semibold text-slate-700 inline-flex items-center gap-1"
                          >
                            <MessageSquareText className="w-3.5 h-3.5 text-indigo-600" /> Explain
                          </button>
                          {task.topic_id && (
                            <button
                              onClick={() => onStartQuizForTopic(task.topic_id)}
                              className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold inline-flex items-center gap-1"
                            >
                              <PlayCircle className="w-3.5 h-3.5" /> Re-Test
                            </button>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
