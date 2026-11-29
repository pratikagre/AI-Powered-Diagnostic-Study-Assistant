import React, { useState } from 'react'
import {
  UploadCloud,
  FileText,
  Trash2,
  Eye,
  GitBranch,
  RotateCcw,
  CheckCircle2,
  BookMarked,
  FileQuestion,
  Layers,
  X,
} from 'lucide-react'
import { api } from '../api'

const DOC_TYPES = [
  {
    id: 'syllabus',
    label: 'Syllabus',
    desc: 'Course outline, units, learning outcomes',
    icon: BookMarked,
    badge: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  },
  {
    id: 'notes',
    label: 'Study Material / Notes',
    desc: 'Textbook chapters, lecture notes (used for RAG)',
    icon: Layers,
    badge: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  },
  {
    id: 'past_paper',
    label: 'Past Exam Papers',
    desc: 'Previous questions mapped to calculate exam weightage',
    icon: FileQuestion,
    badge: 'bg-amber-50 text-amber-700 border-amber-200',
  },
]

export default function Upload({
  documents,
  onRefresh,
  onNavigate,
  userEmail,
}) {
  const [selectedType, setSelectedType] = useState('notes')
  const [uploading, setUploading] = useState(false)
  const [building, setBuilding] = useState(false)
  const [statusMsg, setStatusMsg] = useState('')
  const [error, setError] = useState('')
  const [chunkPreview, setChunkPreview] = useState(null)

  const handleFileChange = async (e) => {
    const files = Array.from(e.target.files || [])
    if (!files.length) return
    setUploading(true)
    setError('')
    setStatusMsg('')
    try {
      for (const f of files) {
        await api.uploadDocument(f, selectedType)
      }
      setStatusMsg(`Uploaded and indexed ${files.length} file(s) into ChromaDB.`)
      await onRefresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const handleDelete = async (docId) => {
    setError('')
    try {
      await api.deleteDocument(docId)
      await onRefresh()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleInspectChunks = async (docId) => {
    try {
      const data = await api.getDocumentChunks(docId)
      setChunkPreview(data)
    } catch (err) {
      setError(err.message)
    }
  }

  const handleBuildTopics = async () => {
    setBuilding(true)
    setError('')
    setStatusMsg('')
    try {
      const res = await api.buildTopics()
      setStatusMsg(
        `Extracted ${res.topics.length} syllabus topics and linked past-paper questions.`
      )
      await onRefresh()
      onNavigate('topics')
    } catch (err) {
      setError(err.message)
    } finally {
      setBuilding(false)
    }
  }

  const handleResetDemo = async () => {
    setBuilding(true)
    setError('')
    try {
      await api.resetDemo()
      setStatusMsg('Demo workspace restored with Bio 201 PDFs, Topic Map, and attempts.')
      await onRefresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setBuilding(false)
    }
  }

  const handleClearWorkspace = async () => {
    setBuilding(true)
    setError('')
    try {
      await api.clearWorkspace()
      setStatusMsg('Workspace cleared. Upload your own syllabus, notes, and past papers.')
      await onRefresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setBuilding(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900">
            1. Material Upload & Ingestion Pipeline
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Files are parsed page-by-page, chunked (~620 chars with overlap), tagged with page/section citations, and indexed into ChromaDB.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {userEmail === 'student@demo.com' && (
            <button
              onClick={handleResetDemo}
              disabled={building}
              className="px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Reset Demo Data
            </button>
          )}
          <button
            onClick={handleClearWorkspace}
            disabled={building}
            className="px-3.5 py-2 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-xs font-semibold text-rose-700 inline-flex items-center gap-1.5"
          >
            <Trash2 className="w-3.5 h-3.5" /> Clear All & Start Fresh
          </button>
          <button
            onClick={handleBuildTopics}
            disabled={building || documents.length === 0}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm inline-flex items-center gap-1.5 disabled:opacity-50"
          >
            <GitBranch className="w-4 h-4" />
            {building ? 'Mapping Syllabus...' : 'Build Topic Map & Link Past Papers'}
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          {statusMsg}
        </div>
      )}
      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-semibold text-rose-700">
          {error}
        </div>
      )}

      <div className="grid md:grid-cols-3 gap-4">
        {DOC_TYPES.map((dt) => {
          const active = selectedType === dt.id
          return (
            <button
              key={dt.id}
              type="button"
              onClick={() => setSelectedType(dt.id)}
              className={`text-left p-4 rounded-2xl border-2 transition ${
                active
                  ? 'border-indigo-600 bg-indigo-50/40 shadow-sm'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${dt.badge}`}>
                  {dt.label}
                </span>
                <dt.icon className={`w-4 h-4 ${active ? 'text-indigo-600' : 'text-slate-400'}`} />
              </div>
              <p className="text-xs text-slate-600">{dt.desc}</p>
            </button>
          )
        })}
      </div>

      <label className="block card-surface p-8 border-2 border-dashed border-slate-300 hover:border-indigo-400 transition cursor-pointer text-center">
        <input
          type="file"
          multiple
          accept=".pdf,.txt,.md"
          onChange={handleFileChange}
          disabled={uploading}
          className="hidden"
        />
        <div className="w-12 h-12 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center mx-auto mb-3">
          <UploadCloud className="w-6 h-6" />
        </div>
        <p className="text-sm font-bold text-slate-800">
          {uploading
            ? 'Extracting pages and indexing into ChromaDB...'
            : `Click to upload ${DOC_TYPES.find((d) => d.id === selectedType)?.label} (.pdf, .txt, .md)`}
        </p>
        <p className="text-xs text-slate-500 mt-1">
          Every chunk is tagged with filename, doc_type, page number, and section heading for strict RAG citations.
        </p>
      </label>

      <div className="card-surface overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <h2 className="text-sm font-bold text-slate-900">
            Indexed Materials ({documents.length})
          </h2>
          <span className="text-xs text-slate-500">
            Total Chunks: {documents.reduce((s, d) => s + (d.chunk_count || 0), 0)}
          </span>
        </div>

        {documents.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No documents uploaded yet. Upload your Syllabus, Study Notes, and Past Papers above.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {documents.map((doc) => {
              const meta = DOC_TYPES.find((d) => d.id === doc.doc_type)
              return (
                <div
                  key={doc.id}
                  className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:bg-slate-50/70"
                >
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <FileText className="w-4 h-4 text-slate-500 shrink-0" />
                      <span className="text-sm font-bold text-slate-900 truncate">
                        {doc.filename}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                          meta?.badge || 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {meta?.label || doc.doc_type}
                      </span>
                      <span className="text-xs text-slate-500 font-mono">
                        {doc.page_count} page(s) • {doc.chunk_count} chunk(s)
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 line-clamp-1">{doc.preview_text}</p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      onClick={() => handleInspectChunks(doc.id)}
                      className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-white inline-flex items-center gap-1"
                    >
                      <Eye className="w-3.5 h-3.5" /> Inspect Chunks
                    </button>
                    <button
                      onClick={() => handleDelete(doc.id)}
                      className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                      title="Delete document"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {chunkPreview && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-2xl w-full max-h-[82vh] flex flex-col overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  Chunk Metadata Preview — {chunkPreview.filename}
                </h3>
                <p className="text-xs text-slate-500">
                  {chunkPreview.chunks.length} indexed chunks stored in ChromaDB
                </p>
              </div>
              <button
                onClick={() => setChunkPreview(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 overflow-y-auto space-y-3">
              {chunkPreview.chunks.map((ch) => (
                <div key={ch.chunk_id} className="p-4 rounded-xl bg-slate-50 border border-slate-200">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                    <span className="text-[11px] font-bold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded">
                      Page {ch.page} • {ch.section_heading}
                    </span>
                    <span className="text-[11px] font-mono text-slate-400">{ch.chunk_id}</span>
                  </div>
                  <p className="text-xs text-slate-700 whitespace-pre-wrap">{ch.content}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
