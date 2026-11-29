import React, { useState } from 'react'
import {
  Stethoscope,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  FileSearch,
  BarChart3,
} from 'lucide-react'
import { api } from '../api'

export default function Login({ onSuccess }) {
  const [mode, setMode] = useState('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('student@demo.com')
  const [password, setPassword] = useState('demo123')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res =
        mode === 'login'
          ? await api.login(email, password)
          : await api.register(name, email, password)
      onSuccess(res.access_token, res.user)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleDemoLogin = async () => {
    setEmail('student@demo.com')
    setPassword('demo123')
    setError('')
    setLoading(true)
    try {
      const res = await api.login('student@demo.com', 'demo123')
      onSuccess(res.access_token, res.user)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900 flex items-center justify-center p-6">
      <div className="max-w-5xl w-full grid md:grid-cols-2 gap-8 items-center">
        <div className="text-white space-y-6">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-indigo-500/20 border border-indigo-400/30 text-indigo-200 text-xs font-semibold">
            <Stethoscope className="w-4 h-4 text-indigo-300" />
            GapFinder AI • Diagnostic Study Doctor
          </div>
          <h1 className="text-4xl font-extrabold tracking-tight leading-tight">
            Find what you don&apos;t know before the exam finds it for you.
          </h1>
          <p className="text-slate-300 text-sm leading-relaxed">
            Upload your syllabus, notes, and past papers. GapFinder AI tests your understanding with citation-grounded questions, diagnoses weak spots, and builds a personalized revision plan that adapts as you improve.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
            {[
              {
                icon: FileSearch,
                title: 'Strict Two-Stage RAG',
                desc: 'Every question & answer cites exact page numbers.',
              },
              {
                icon: BarChart3,
                title: 'Weak / Medium / Strong',
                desc: 'Data-backed Gap Report ranked by exam weightage.',
              },
              {
                icon: Sparkles,
                title: 'Adaptive Study Plan',
                desc: 'Updates automatically as your re-test scores rise.',
              },
              {
                icon: ShieldCheck,
                title: 'Hallucination-Free Tutor',
                desc: 'Refuses outside trivia; teaches strictly from your files.',
              },
            ].map((item, idx) => (
              <div
                key={idx}
                className="p-3.5 rounded-xl bg-white/5 border border-white/10 space-y-1"
              >
                <item.icon className="w-4 h-4 text-indigo-300" />
                <div className="text-xs font-bold text-white">{item.title}</div>
                <div className="text-[11px] text-slate-300">{item.desc}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-3xl shadow-2xl p-8 border border-slate-200">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h2 className="text-xl font-bold text-slate-900">
                {mode === 'login' ? 'Student Sign In' : 'Create Student Account'}
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Saved syllabus, quizzes, gap reports & progress
              </p>
            </div>
            <div className="flex rounded-xl bg-slate-100 p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setMode('login')}
                className={`px-3 py-1.5 rounded-lg transition ${
                  mode === 'login' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
                }`}
              >
                Login
              </button>
              <button
                type="button"
                onClick={() => setMode('register')}
                className={`px-3 py-1.5 rounded-lg transition ${
                  mode === 'register' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
                }`}
              >
                Register
              </button>
            </div>
          </div>

          <div className="mb-5 p-4 rounded-2xl bg-indigo-50/80 border border-indigo-200">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-bold text-indigo-900 flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-indigo-600" />
                  Ready-to-Test Judge Demo Account
                </div>
                <p className="text-xs text-indigo-700 mt-1">
                  Email: <code className="font-mono font-semibold">student@demo.com</code>
                  <br />
                  Password: <code className="font-mono font-semibold">demo123</code>
                </p>
              </div>
              <button
                type="button"
                onClick={handleDemoLogin}
                disabled={loading}
                className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm whitespace-nowrap transition"
              >
                1-Click Demo Login
              </button>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Alex Rivera"
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Password
              </label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            {error && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-bold flex items-center justify-center gap-2 transition disabled:opacity-50"
            >
              {loading
                ? 'Signing in...'
                : mode === 'login'
                ? 'Sign In to Study Workspace'
                : 'Create Account & Start'}
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
