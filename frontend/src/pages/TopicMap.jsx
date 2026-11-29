import React, { useState } from 'react'
import {
  GitBranch,
  Flame,
  ChevronDown,
  ChevronUp,
  PlayCircle,
  MessageSquareText,
  RefreshCw,
} from 'lucide-react'
import { api } from '../api'

export default function TopicMap({ topics, onRefresh, onStartQuizForTopic, onOpenChat }) {
  const [expandedId, setExpandedId] = useState(topics[0]?.id || null)
  const [rebuilding, setRebuilding] = useState(false)
  const [error, setError] = useState('')

  const handleRebuild = async () => {
    setRebuilding(true)
    setError('')
    try {
      await api.buildTopics()
      await onRefresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setRebuilding(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900">
            2. Syllabus Topic Map & Exam Weightage
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Structured syllabus tree linked via vector similarity to your Past Exam Papers. High-weightage topics carry greater urgency in your Revision Plan.
          </p>
        </div>

        <button
          onClick={handleRebuild}
          disabled={rebuilding}
          className="px-4 py-2 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-xs font-bold text-slate-700 inline-flex items-center gap-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${rebuilding ? 'animate-spin' : ''}`} />
          Re-extract & Link Past Papers
        </button>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-semibold text-rose-700">
          {error}
        </div>
      )}

      {topics.length === 0 ? (
        <div className="card-surface p-10 text-center space-y-3">
          <GitBranch className="w-8 h-8 text-slate-400 mx-auto" />
          <p className="text-sm font-semibold text-slate-700">No Topic Map built yet.</p>
          <p className="text-xs text-slate-500">
            Upload your syllabus and past papers on the Upload tab, then click &ldquo;Build Topic Map&rdquo;.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {topics.map((topic, idx) => {
            const isOpen = expandedId === topic.id
            return (
              <div key={topic.id} className="card-surface overflow-hidden">
                <div className="p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                  <div className="space-y-2 flex-1">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <span className="w-7 h-7 rounded-lg bg-indigo-50 text-indigo-700 font-bold text-xs flex items-center justify-center">
                        {idx + 1}
                      </span>
                      <h3 className="text-base font-bold text-slate-900">{topic.name}</h3>
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 text-xs font-semibold">
                        <Flame className="w-3.5 h-3.5 text-amber-500" />
                        {topic.past_paper_frequency} Past Paper Qs ({topic.exam_weightage}% weight)
                      </span>
                    </div>

                    <div className="w-full max-w-md bg-slate-100 rounded-full h-2 overflow-hidden">
                      <div
                        className="bg-indigo-600 h-2 rounded-full transition-all"
                        style={{ width: `${Math.min(100, Math.max(6, topic.exam_weightage))}%` }}
                      />
                    </div>

                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {(topic.subtopics || []).map((sub, i) => (
                        <span
                          key={i}
                          className="text-[11px] px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 font-medium"
                        >
                          {sub}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <button
                      onClick={() => onOpenChat(topic.name)}
                      className="px-3 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5"
                    >
                      <MessageSquareText className="w-3.5 h-3.5 text-indigo-600" /> Explain Topic
                    </button>
                    <button
                      onClick={() => onStartQuizForTopic(topic.id)}
                      className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center gap-1.5"
                    >
                      <PlayCircle className="w-3.5 h-3.5" /> Test This Topic
                    </button>
                    <button
                      onClick={() => setExpandedId(isOpen ? null : topic.id)}
                      className="p-2 rounded-xl border border-slate-200 text-slate-500 hover:bg-slate-50"
                      title="Show linked past paper questions"
                    >
                      {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                {isOpen && (
                  <div className="px-5 pb-5 pt-3 border-t border-slate-100 bg-slate-50/60">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2.5">
                      Linked Past-Paper Questions ({topic.linked_questions?.length || 0})
                    </h4>
                    {!topic.linked_questions || topic.linked_questions.length === 0 ? (
                      <p className="text-xs text-slate-500 italic">
                        No past-paper questions mapped to this unit yet.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {topic.linked_questions.map((pq) => (
                          <div
                            key={pq.id}
                            className="p-3 rounded-xl bg-white border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                          >
                            <p className="text-xs text-slate-800 font-medium">{pq.question_text}</p>
                            <div className="flex items-center gap-2 shrink-0">
                              <span className="text-[11px] font-mono text-slate-500 bg-slate-100 px-2 py-0.5 rounded">
                                Match {(pq.similarity_score * 100).toFixed(0)}%
                              </span>
                              <span className="text-[11px] font-semibold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded">
                                {pq.citation}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
