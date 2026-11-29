import React, { useState } from 'react'
import {
  Database,
  Sparkles,
  ShieldCheck,
  ArrowRight,
  Lock,
  Cpu,
  CheckCircle2,
} from 'lucide-react'
import { api } from '../api'

export default function Architecture({ llmStatus, onLlmUpdated }) {
  const [provider, setProvider] = useState(llmStatus?.provider || 'local')
  const [apiKey, setApiKey] = useState('')
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState('')

  const handleSaveProvider = async (e) => {
    e.preventDefault()
    setSaving(true)
    setMsg('')
    try {
      const res = await api.configureLlm(provider, apiKey)
      onLlmUpdated(res.llm)
      setMsg(
        `Active Stage B Generator updated to: ${res.llm.provider} (${res.llm.model}).`
      )
      setApiKey('')
    } catch (err) {
      setMsg(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-slate-900">
          RAG Architecture: Retrieval vs. Generation Separation
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Mandatory architectural transparency: how GapFinder AI guarantees grounded questions, cited explanations, and zero hallucinations.
        </p>
      </div>

      <div className="grid md:grid-cols-2 gap-6">
        <div className="card-surface p-6 border-t-4 border-t-emerald-500 space-y-3">
          <div className="flex items-center justify-between">
            <span className="px-3 py-1 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 text-xs font-bold inline-flex items-center gap-1.5">
              <Database className="w-3.5 h-3.5" /> STAGE A: RETRIEVAL ONLY
            </span>
            <span className="text-xs font-mono text-slate-500">Zero LLM Calls</span>
          </div>
          <h2 className="text-base font-extrabold text-slate-900">
            Deterministic Vector + Lexical Search (ChromaDB)
          </h2>
          <p className="text-xs text-slate-600 leading-relaxed">
            In <code className="font-mono bg-slate-100 px-1 rounded">backend/rag_engine.py</code>,{' '}
            <code className="font-mono bg-slate-100 px-1 rounded">retrieve_context()</code> runs standalone before any prompt is built:
          </p>
          <ul className="text-xs text-slate-700 space-y-1.5 list-disc pl-5">
            <li>
              Filters ChromaDB strictly by <code className="font-mono">user_id</code> and{' '}
              <code className="font-mono">doc_type=&quot;notes&quot;</code>.
            </li>
            <li>
              Computes hybrid relevance (60% vector cosine similarity + 40% technical term overlap) and drops chunks below threshold.
            </li>
            <li>
              Attaches immutable source metadata (<code className="font-mono">filename</code>,{' '}
              <code className="font-mono">page</code>, <code className="font-mono">section_heading</code>).
            </li>
            <li>
              Used in <strong>Past-Paper Topic Mapping</strong>, <strong>Diagnostic Quiz Grounding</strong>,{' '}
              <strong>Revision Citations</strong>, and <strong>Explain-This-Topic Chat</strong>.
            </li>
          </ul>
        </div>

        <div className="card-surface p-6 border-t-4 border-t-indigo-600 space-y-3">
          <div className="flex items-center justify-between">
            <span className="px-3 py-1 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 text-xs font-bold inline-flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" /> STAGE B: CONSTRAINED GENERATION
            </span>
            <span className="text-xs font-mono text-slate-500">Strict Context Boundary</span>
          </div>
          <h2 className="text-base font-extrabold text-slate-900">
            Grounded Synthesis & Refusal Guardrails
          </h2>
          <p className="text-xs text-slate-600 leading-relaxed">
            Stage B functions (<code className="font-mono bg-slate-100 px-1 rounded">generate_grounded_quiz</code>,{' '}
            <code className="font-mono bg-slate-100 px-1 rounded">evaluate_answer_grounded</code>,{' '}
            <code className="font-mono bg-slate-100 px-1 rounded">answer_topic_chat_grounded</code>) receive <strong>only</strong> Stage A&apos;s output:
          </p>
          <ul className="text-xs text-slate-700 space-y-1.5 list-disc pl-5">
            <li>
              Cannot query external knowledge or invent citations; every citation is validated against Stage A&apos;s retrieved metadata set.
            </li>
            <li>
              If Stage A returns empty or sub-threshold chunks (e.g. out-of-scope trivia), Stage B{' '}
              <strong>refuses to answer</strong> and explains the material does not cover it.
            </li>
            <li>
              Every quiz question &amp; chat response exposes an <strong>&ldquo;Inspect Stage A Chunks&rdquo;</strong> button for live auditability.
            </li>
          </ul>
        </div>
      </div>

      <div className="card-surface p-6 space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-xs font-bold text-slate-700">
          <span className="px-3 py-1.5 rounded-xl bg-slate-100">1. Upload PDFs/TXTs</span>
          <ArrowRight className="w-4 h-4 text-slate-400" />
          <span className="px-3 py-1.5 rounded-xl bg-emerald-50 text-emerald-800 border border-emerald-200">
            2. Stage A Retrieval (ChromaDB)
          </span>
          <ArrowRight className="w-4 h-4 text-slate-400" />
          <span className="px-3 py-1.5 rounded-xl bg-indigo-50 text-indigo-800 border border-indigo-200">
            3. Stage B Grounded Quiz &amp; Chat
          </span>
          <ArrowRight className="w-4 h-4 text-slate-400" />
          <span className="px-3 py-1.5 rounded-xl bg-rose-50 text-rose-800 border border-rose-200">
            4. Gap Diagnosis (Weak/Med/Strong)
          </span>
          <ArrowRight className="w-4 h-4 text-slate-400" />
          <span className="px-3 py-1.5 rounded-xl bg-amber-50 text-amber-800 border border-amber-200">
            5. Re-Test → Plan Adapts
          </span>
        </div>
      </div>

      <div className="card-surface p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-slate-100 text-slate-700">
              <Cpu className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Stage B Generator Engine Configuration
              </h3>
              <p className="text-xs text-slate-500">
                Currently running: <strong className="text-indigo-700">{llmStatus?.provider}</strong> ({llmStatus?.model})
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-full border border-emerald-200">
            <ShieldCheck className="w-3.5 h-3.5" /> Works Offline & Online
          </span>
        </div>

        <form onSubmit={handleSaveProvider} className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Generator Mode
            </label>
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold bg-slate-50"
            >
              <option value="local">Built-in Grounded Local Mode (Zero API Key)</option>
              <option value="gemini">Google Gemini API (gemini-2.5-flash)</option>
              <option value="openai">OpenAI API (gpt-4o-mini)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Optional Runtime API Key (Kept in Memory Only)
            </label>
            <div className="relative">
              <Lock className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="password"
                value={apiKey}
                disabled={provider === 'local'}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={provider === 'local' ? 'Not needed in local mode' : 'Paste API key...'}
                className="w-full rounded-xl border border-slate-200 pl-8 pr-3 py-2 text-xs disabled:bg-slate-100"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={saving}
            className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold"
          >
            {saving ? 'Applying...' : 'Apply Stage B Mode'}
          </button>
        </form>

        {msg && (
          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-800 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            {msg}
          </div>
        )}
      </div>
    </div>
  )
}
