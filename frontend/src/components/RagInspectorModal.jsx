import React from 'react'
import { X, Database, Sparkles, FileText, ShieldCheck } from 'lucide-react'

export default function RagInspectorModal({ isOpen, onClose, title, citation, chunks = [] }) {
  if (!isOpen) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-2xl w-full max-h-[85vh] flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100 bg-slate-50/80">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-indigo-50 text-indigo-600">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Two-Stage RAG Pipeline Proof
              </h3>
              <p className="text-xs text-slate-500">
                Stage A (Deterministic Retrieval) → Stage B (Constrained Synthesis)
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-5">
          {title && (
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
              <div className="flex items-center gap-2 text-xs font-semibold text-indigo-700 mb-1">
                <Sparkles className="w-3.5 h-3.5" /> Stage B Output (Grounded In Excerpts Below)
              </div>
              <p className="text-sm font-medium text-slate-800">{title}</p>
              {citation && (
                <div className="mt-2 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-indigo-50 text-indigo-700 text-xs font-medium">
                  <FileText className="w-3.5 h-3.5" /> Cited Source: {citation}
                </div>
              )}
            </div>
          )}

          <div>
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-700 mb-3">
              <Database className="w-4 h-4" />
              Stage A: Retrieved Source Chunks ({chunks.length}) — Zero LLM Involvement
            </div>
            {chunks.length === 0 ? (
              <p className="text-sm text-slate-500 italic">
                No source chunks met the retrieval threshold for this query. Stage B therefore refused outside knowledge.
              </p>
            ) : (
              <div className="space-y-3">
                {chunks.map((c, idx) => (
                  <div
                    key={c.chunk_id || idx}
                    className="p-4 rounded-xl border border-emerald-200/80 bg-emerald-50/40"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <span className="text-xs font-semibold text-emerald-900 bg-emerald-100 px-2.5 py-0.5 rounded-md">
                        {c.citation}
                      </span>
                      <span className="text-xs font-mono text-slate-600">
                        Hybrid Score: {(c.score * 100).toFixed(0)}%
                      </span>
                    </div>
                    <p className="text-xs leading-relaxed text-slate-700 whitespace-pre-wrap">
                      {c.content}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
