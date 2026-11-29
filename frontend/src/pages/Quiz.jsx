import React, { useEffect, useState } from 'react'
import {
  Play,
  CheckCircle2,
  XCircle,
  FileText,
  Database,
  ArrowRight,
  Sparkles,
  History,
} from 'lucide-react'
import { api } from '../api'
import RagInspectorModal from '../components/RagInspectorModal'

export default function Quiz({
  topics,
  pendingTopicId,
  onClearPendingTopic,
  onQuizSubmitted,
  onNavigate,
}) {
  const [focusMode, setFocusMode] = useState('all')
  const [selectedTopicId, setSelectedTopicId] = useState('')
  const [questionsPerTopic, setQuestionsPerTopic] = useState(2)
  const [includeShort, setIncludeShort] = useState(true)

  const [activeAttempt, setActiveAttempt] = useState(null)
  const [answers, setAnswers] = useState({})
  const [attemptsHistory, setAttemptsHistory] = useState([])
  const [loading, setLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [inspectQuestion, setInspectQuestion] = useState(null)

  const loadHistory = async () => {
    try {
      const res = await api.listAttempts()
      setAttemptsHistory(res.attempts || [])
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadHistory()
  }, [])

  useEffect(() => {
    if (pendingTopicId) {
      setFocusMode('single_topic')
      setSelectedTopicId(String(pendingTopicId))
      handleGenerate('single_topic', [pendingTopicId])
      onClearPendingTopic()
    }
  }, [pendingTopicId])

  const handleGenerate = async (overrideMode = null, overrideTopicIds = null) => {
    setLoading(true)
    setError('')
    try {
      const mode = overrideMode || focusMode
      const topicIds =
        overrideTopicIds ||
        (mode === 'single_topic' && selectedTopicId ? [Number(selectedTopicId)] : null)

      const res = await api.generateQuiz({
        topic_ids: topicIds,
        focus_mode: mode,
        questions_per_topic: Number(questionsPerTopic),
        include_short_answer: includeShort,
      })
      setActiveAttempt(res)
      setAnswers({})
      await loadHistory()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleLoadAttempt = async (id) => {
    setLoading(true)
    setError('')
    try {
      const res = await api.getAttempt(id)
      setActiveAttempt(res)
      const prefill = {}
      for (const q of res.questions || []) {
        if (q.student_answer != null) prefill[q.id] = q.student_answer
      }
      setAnswers(prefill)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async () => {
    if (!activeAttempt) return
    setSubmitting(true)
    setError('')
    try {
      const payload = activeAttempt.questions.map((q) => ({
        question_id: q.id,
        student_answer: answers[q.id] || '',
      }))
      const res = await api.submitQuiz(activeAttempt.id, payload)
      setActiveAttempt(res.attempt)
      await loadHistory()
      await onQuizSubmitted()
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900">
            3. Grounded Diagnostic Quiz
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Every question is generated strictly from Stage A retrieved excerpts and carries an exact source citation. Submitting automatically updates your Gap Report & Revision Plan.
          </p>
        </div>
      </div>

      <div className="card-surface p-5">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 items-end">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Diagnostic Mode
            </label>
            <select
              value={focusMode}
              onChange={(e) => setFocusMode(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold bg-slate-50"
            >
              <option value="all">Full Syllabus Coverage</option>
              <option value="weak_and_untested">Weak & Medium Topics Re-Test</option>
              <option value="single_topic">Single Topic Deep Check</option>
            </select>
          </div>

          {focusMode === 'single_topic' ? (
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Select Topic
              </label>
              <select
                value={selectedTopicId}
                onChange={(e) => setSelectedTopicId(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold bg-slate-50"
              >
                <option value="">Choose a topic...</option>
                {topics.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Questions per Topic
              </label>
              <select
                value={questionsPerTopic}
                onChange={(e) => setQuestionsPerTopic(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold bg-slate-50"
              >
                <option value={1}>1 per topic</option>
                <option value={2}>2 per topic (Recommended)</option>
                <option value={3}>3 per topic</option>
              </select>
            </div>
          )}

          <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 pb-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeShort}
              onChange={(e) => setIncludeShort(e.target.checked)}
              className="rounded border-slate-300 text-indigo-600"
            />
            Include Short-Answer Questions
          </label>

          <button
            onClick={() => handleGenerate()}
            disabled={loading || (focusMode === 'single_topic' && !selectedTopicId)}
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center justify-center gap-2 disabled:opacity-50"
          >
            <Play className="w-4 h-4" />
            {loading ? 'Retrieving & Generating...' : 'Generate Grounded Quiz'}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-semibold text-rose-700">
          {error}
        </div>
      )}

      {activeAttempt && (
        <div className="space-y-4">
          <div className="card-surface p-5 flex flex-wrap items-center justify-between gap-4 bg-gradient-to-r from-indigo-50/70 to-white">
            <div>
              <div className="flex items-center gap-2">
                <span className="text-base font-extrabold text-slate-900">
                  {activeAttempt.title}
                </span>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
                    activeAttempt.status === 'submitted'
                      ? 'bg-emerald-100 text-emerald-800'
                      : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  {activeAttempt.status === 'submitted'
                    ? `Score: ${activeAttempt.score_pct}% (${activeAttempt.correct_count}/${activeAttempt.total_questions})`
                    : `${activeAttempt.total_questions} Questions • Ready`}
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                Click &ldquo;Inspect Stage A Chunks&rdquo; on any question to verify the exact source retrieved before generation.
              </p>
            </div>

            {activeAttempt.status === 'submitted' && (
              <div className="flex items-center gap-2">
                <button
                  onClick={() => onNavigate('gap-report')}
                  className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold inline-flex items-center gap-1.5"
                >
                  View Updated Gap Report <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => onNavigate('plan')}
                  className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center gap-1.5"
                >
                  <Sparkles className="w-3.5 h-3.5" /> View Adapted Plan
                </button>
              </div>
            )}
          </div>

          {activeAttempt.questions.map((q, idx) => {
            const submitted = activeAttempt.status === 'submitted'
            return (
              <div key={q.id} className="card-surface p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded-lg bg-slate-100 text-slate-800 text-xs font-bold">
                      Q{idx + 1} • {q.question_type === 'short_answer' ? 'Short Answer' : 'MCQ'}
                    </span>
                    <span className="text-xs font-semibold text-indigo-700 bg-indigo-50 px-2.5 py-0.5 rounded-lg">
                      {q.topic_name}
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-lg">
                      <FileText className="w-3 h-3" /> {q.citation}
                    </span>
                    <button
                      type="button"
                      onClick={() => setInspectQuestion(q)}
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-600 hover:text-indigo-800 px-2 py-1 rounded-lg hover:bg-indigo-50"
                    >
                      <Database className="w-3.5 h-3.5" /> Inspect Stage A Chunks
                    </button>
                  </div>
                </div>

                <p className="text-sm font-bold text-slate-900 leading-relaxed">
                  {q.question_text}
                </p>

                {q.question_type === 'mcq' ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {q.options.map((opt, optIdx) => {
                      const chosen = answers[q.id] === opt
                      const isCorrectOpt = submitted && q.correct_answer === opt
                      const isWrongChosen = submitted && chosen && !q.is_correct

                      let cls =
                        'border-slate-200 bg-white hover:border-indigo-300 text-slate-800'
                      if (chosen && !submitted) {
                        cls = 'border-indigo-600 bg-indigo-50 text-indigo-900 ring-1 ring-indigo-600'
                      } else if (isCorrectOpt) {
                        cls = 'border-emerald-500 bg-emerald-50 text-emerald-900'
                      } else if (isWrongChosen) {
                        cls = 'border-rose-500 bg-rose-50 text-rose-900'
                      }

                      return (
                        <button
                          key={optIdx}
                          type="button"
                          disabled={submitted}
                          onClick={() => setAnswers((p) => ({ ...p, [q.id]: opt }))}
                          className={`text-left p-3.5 rounded-xl border text-xs font-medium transition flex items-center justify-between gap-2 ${cls}`}
                        >
                          <span>{opt}</span>
                          {isCorrectOpt && <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />}
                          {isWrongChosen && <XCircle className="w-4 h-4 text-rose-600 shrink-0" />}
                        </button>
                      )
                    })}
                  </div>
                ) : (
                  <textarea
                    rows={3}
                    disabled={submitted}
                    value={answers[q.id] || ''}
                    onChange={(e) => setAnswers((p) => ({ ...p, [q.id]: e.target.value }))}
                    placeholder="Write your concise answer grounded in the study material..."
                    className="w-full rounded-xl border border-slate-200 p-3.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                  />
                )}

                {submitted && (
                  <div
                    className={`p-4 rounded-xl border text-xs leading-relaxed ${
                      q.is_correct
                        ? 'bg-emerald-50/70 border-emerald-200 text-emerald-900'
                        : 'bg-rose-50/70 border-rose-200 text-rose-900'
                    }`}
                  >
                    <div className="font-bold flex items-center gap-1.5 mb-1">
                      {q.is_correct ? (
                        <>
                          <CheckCircle2 className="w-4 h-4 text-emerald-600" /> Correct
                        </>
                      ) : (
                        <>
                          <XCircle className="w-4 h-4 text-rose-600" /> Needs Review
                        </>
                      )}
                    </div>
                    <p>{q.explanation}</p>
                  </div>
                )}
              </div>
            )
          })}

          {activeAttempt.status !== 'submitted' && (
            <div className="flex justify-end">
              <button
                onClick={handleSubmit}
                disabled={submitting}
                className="px-6 py-3 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-bold shadow-lg disabled:opacity-50"
              >
                {submitting ? 'Grading & Updating Diagnosis...' : 'Submit Answers & Run Diagnosis'}
              </button>
            </div>
          )}
        </div>
      )}

      {attemptsHistory.length > 0 && (
        <div className="card-surface overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-2">
            <History className="w-4 h-4 text-slate-500" />
            <h2 className="text-sm font-bold text-slate-900">
              Previous Quiz Attempts ({attemptsHistory.length})
            </h2>
          </div>
          <div className="divide-y divide-slate-100">
            {attemptsHistory.map((att) => (
              <div
                key={att.id}
                className="px-6 py-3.5 flex items-center justify-between gap-4 hover:bg-slate-50"
              >
                <div>
                  <div className="text-xs font-bold text-slate-900">{att.title}</div>
                  <div className="text-[11px] text-slate-500">
                    {att.total_questions} questions • Status: {att.status}
                    {att.status === 'submitted' && ` • Score: ${att.score_pct}%`}
                  </div>
                </div>
                <button
                  onClick={() => handleLoadAttempt(att.id)}
                  className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                >
                  {att.status === 'submitted' ? 'Review Feedback' : 'Resume Quiz'}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      <RagInspectorModal
        isOpen={Boolean(inspectQuestion)}
        onClose={() => setInspectQuestion(null)}
        title={inspectQuestion?.question_text}
        citation={inspectQuestion?.citation}
        chunks={inspectQuestion?.retrieved_chunks || []}
      />
    </div>
  )
}
