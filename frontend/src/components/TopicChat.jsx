import React, { useEffect, useRef, useState } from 'react'
import {
  Send,
  BookOpen,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
  Database,
  AlertCircle,
} from 'lucide-react'
import { api } from '../api'
import RagInspectorModal from './RagInspectorModal'

export default function TopicChat({
  isOpen,
  onClose,
  topics = [],
  initialTopic = 'General',
  embedded = false,
}) {
  const [selectedTopic, setSelectedTopic] = useState(initialTopic || 'General')
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [inspectMsg, setInspectMsg] = useState(null)
  const bottomRef = useRef(null)

  useEffect(() => {
    if (initialTopic) setSelectedTopic(initialTopic)
  }, [initialTopic])

  useEffect(() => {
    if (!isOpen && !embedded) return
    api
      .getChat()
      .then((res) => setMessages(res.messages || []))
      .catch((e) => setError(e.message))
  }, [isOpen, embedded])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  if (!isOpen && !embedded) return null

  const handleSend = async (e, customQ = null) => {
    if (e) e.preventDefault()
    const qText = (customQ ?? question).trim()
    if (!qText || loading) return

    setError('')
    setLoading(true)
    const optimisticUser = {
      id: `tmp-${Date.now()}`,
      topic_name: selectedTopic,
      role: 'user',
      content: qText,
      citations: [],
      retrieved_chunks: [],
    }
    setMessages((prev) => [...prev, optimisticUser])
    if (!customQ) setQuestion('')

    try {
      const res = await api.askChat(selectedTopic, qText)
      setMessages((prev) => [...prev, res.message])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleClear = async () => {
    await api.clearChat()
    setMessages([])
  }

  const quickPrompts = [
    selectedTopic !== 'General'
      ? `Explain ${selectedTopic} using only my uploaded notes`
      : 'Summarize the key mechanisms in my notes',
    'What is the difference between competitive and non-competitive inhibition?',
    'Who won the 1998 FIFA World Cup? (Test out-of-scope refusal)',
  ]

  const content = (
    <div className="flex flex-col h-full bg-white">
      <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50/70">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-indigo-600 text-white shadow-sm">
            <BookOpen className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Explain This Topic (Grounded RAG)
            </h3>
            <p className="text-xs text-slate-500">
              Answers strictly from your uploaded study notes
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            onClick={handleClear}
            title="Clear chat history"
            className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
          >
            <Trash2 className="w-4 h-4" />
          </button>
          {!embedded && (
            <button
              onClick={onClose}
              className="p-2 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      <div className="px-5 py-3 border-b border-slate-100 bg-white flex flex-wrap items-center gap-2">
        <label className="text-xs font-semibold text-slate-600">Topic Context:</label>
        <select
          value={selectedTopic}
          onChange={(e) => setSelectedTopic(e.target.value)}
          className="flex-1 min-w-[180px] text-xs font-medium rounded-lg border border-slate-200 px-2.5 py-1.5 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          <option value="General">All Uploaded Study Material</option>
          {topics.map((t) => (
            <option key={t.id} value={t.name}>
              {t.name}
            </option>
          ))}
        </select>
        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 bg-emerald-50 px-2 py-1 rounded-md border border-emerald-200">
          <ShieldCheck className="w-3.5 h-3.5" /> No Outside Knowledge
        </span>
      </div>

      <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-slate-50/40">
        {messages.length === 0 && (
          <div className="text-center py-8 px-4 space-y-3">
            <div className="w-11 h-11 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center mx-auto">
              <Sparkles className="w-5 h-5" />
            </div>
            <p className="text-sm font-semibold text-slate-800">
              Ask about any concept in your uploaded notes
            </p>
            <p className="text-xs text-slate-500 max-w-sm mx-auto">
              Stage A retrieves matching excerpts first; Stage B synthesizes an explanation with page citations — and refuses questions outside your files.
            </p>
          </div>
        )}

        {messages.map((m, idx) => (
          <div
            key={m.id || idx}
            className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
          >
            <div
              className={`max-w-[90%] rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                m.role === 'user'
                  ? 'bg-indigo-600 text-white rounded-br-sm'
                  : 'bg-white border border-slate-200 text-slate-800 rounded-bl-sm shadow-sm'
              }`}
            >
              {m.role === 'assistant' && m.topic_name && (
                <div className="text-[10px] font-bold uppercase tracking-wider text-indigo-600 mb-1">
                  {m.topic_name}
                </div>
              )}
              <div className="whitespace-pre-wrap">{m.content}</div>

              {m.role === 'assistant' && (
                <div className="mt-3 pt-2.5 border-t border-slate-100 flex flex-wrap items-center gap-1.5">
                  {m.citations && m.citations.length > 0 ? (
                    m.citations.map((cit, i) => (
                      <span
                        key={i}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-medium"
                      >
                        {cit}
                      </span>
                    ))
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-50 text-amber-700 border border-amber-200 text-[11px] font-medium">
                      <AlertCircle className="w-3 h-3" /> Outside Material Scope
                    </span>
                  )}
                  <button
                    onClick={() => setInspectMsg(m)}
                    className="ml-auto inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-600 hover:text-indigo-800"
                  >
                    <Database className="w-3 h-3" /> View Stage A Chunks
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="text-xs text-slate-500 italic">
            Running Stage A retrieval → Stage B grounded synthesis...
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="px-4 py-2 border-t border-slate-100 bg-white flex flex-wrap gap-1.5">
        {quickPrompts.map((qp, i) => (
          <button
            key={i}
            onClick={() => handleSend(null, qp)}
            className="text-[11px] px-2.5 py-1 rounded-full bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-600 transition"
          >
            {qp}
          </button>
        ))}
      </div>

      {error && (
        <div className="px-4 py-2 text-xs text-rose-600 bg-rose-50 border-t border-rose-200">
          {error}
        </div>
      )}

      <form onSubmit={handleSend} className="p-4 border-t border-slate-200 bg-white flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about a topic from your notes..."
          className="flex-1 text-sm rounded-xl border border-slate-200 px-3.5 py-2.5 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="px-4 py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 disabled:opacity-50 inline-flex items-center gap-1.5"
        >
          <Send className="w-4 h-4" /> Ask
        </button>
      </form>

      <RagInspectorModal
        isOpen={Boolean(inspectMsg)}
        onClose={() => setInspectMsg(null)}
        title={inspectMsg?.content}
        citation={inspectMsg?.citations?.join(' | ')}
        chunks={inspectMsg?.retrieved_chunks || []}
      />
    </div>
  )

  if (embedded) return content

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-900/30 backdrop-blur-[1px]">
      <div className="w-full max-w-md h-full shadow-2xl border-l border-slate-200">
        {content}
      </div>
    </div>
  )
}
