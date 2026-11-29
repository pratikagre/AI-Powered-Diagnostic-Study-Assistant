import React, { useCallback, useEffect, useState } from 'react'
import {
  Stethoscope,
  UploadCloud,
  GitBranch,
  ClipboardCheck,
  Activity,
  CalendarClock,
  LineChart,
  ShieldCheck,
  MessageSquareText,
  LogOut,
} from 'lucide-react'
import { api, clearAuth, getSavedUser, getToken, saveAuth } from './api'
import Login from './pages/Login'
import Upload from './pages/Upload'
import TopicMap from './pages/TopicMap'
import Quiz from './pages/Quiz'
import GapReport from './pages/GapReport'
import RevisionPlan from './pages/RevisionPlan'
import Dashboard from './pages/Dashboard'
import Architecture from './pages/Architecture'
import TopicChat from './components/TopicChat'

const NAV_ITEMS = [
  { id: 'gap-report', label: 'Gap Report', icon: Activity, step: '4' },
  { id: 'plan', label: 'Revision Plan', icon: CalendarClock, step: '5' },
  { id: 'quiz', label: 'Diagnostic Quiz', icon: ClipboardCheck, step: '3' },
  { id: 'topics', label: 'Topic Map', icon: GitBranch, step: '2' },
  { id: 'upload', label: 'Upload Materials', icon: UploadCloud, step: '1' },
  { id: 'progress', label: 'Progress', icon: LineChart, step: '6' },
  { id: 'architecture', label: 'RAG Architecture', icon: ShieldCheck, step: 'AI' },
]

export default function App() {
  const [user, setUser] = useState(() => (getToken() ? getSavedUser() : null))
  const [activeTab, setActiveTab] = useState('gap-report')
  const [llmStatus, setLlmStatus] = useState({ provider: 'grounded-local', model: 'deterministic-extractive-v1' })

  const [documents, setDocuments] = useState([])
  const [topics, setTopics] = useState([])
  const [gapReport, setGapReport] = useState(null)
  const [planData, setPlanData] = useState(null)
  const [progress, setProgress] = useState(null)
  const [loadingWorkspace, setLoadingWorkspace] = useState(false)

  const [pendingQuizTopicId, setPendingQuizTopicId] = useState(null)
  const [chatOpen, setChatOpen] = useState(false)
  const [chatTopic, setChatTopic] = useState('General')

  const loadWorkspace = useCallback(async () => {
    if (!getToken()) return
    setLoadingWorkspace(true)
    try {
      const [h, docsRes, topRes, gapRes, planRes, progRes] = await Promise.all([
        api.health(),
        api.listDocuments(),
        api.getTopics(),
        api.getGapReport(),
        api.getRevisionPlan(),
        api.getProgress(),
      ])
      setLlmStatus(h.llm)
      setDocuments(docsRes.documents || [])
      setTopics(topRes.topics || [])
      setGapReport(gapRes)
      setPlanData(planRes)
      setProgress(progRes)
    } catch (err) {
      if (err.message.toLowerCase().includes('auth') || err.message.toLowerCase().includes('session')) {
        clearAuth()
        setUser(null)
      }
    } finally {
      setLoadingWorkspace(false)
    }
  }, [])

  useEffect(() => {
    if (user) {
      loadWorkspace()
    }
  }, [user, loadWorkspace])

  const handleLoginSuccess = (token, loggedUser) => {
    saveAuth(token, loggedUser)
    setUser(loggedUser)
    setActiveTab('gap-report')
  }

  const handleLogout = () => {
    clearAuth()
    setUser(null)
    setDocuments([])
    setTopics([])
    setGapReport(null)
    setPlanData(null)
    setProgress(null)
  }

  const handleStartQuizForTopic = (topicId) => {
    setPendingQuizTopicId(topicId)
    setActiveTab('quiz')
  }

  const handleOpenChat = (topicName = 'General') => {
    setChatTopic(topicName || 'General')
    setChatOpen(true)
  }

  if (!user) {
    return <Login onSuccess={handleLoginSuccess} />
  }

  const weakCount = gapReport?.summary?.weak_count || 0

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center shadow-sm">
              <Stethoscope className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-extrabold text-slate-900 tracking-tight">
                  GapFinder AI
                </span>
                <span className="hidden sm:inline-flex text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                  {llmStatus.provider}
                </span>
              </div>
              <p className="text-[11px] text-slate-500 hidden sm:block">
                Upload → Topic Map → Grounded Quiz → Gap Diagnosis → Adaptive Plan
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={() => handleOpenChat('General')}
              className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm inline-flex items-center gap-1.5"
            >
              <MessageSquareText className="w-4 h-4" />
              <span className="hidden sm:inline">Explain This Topic</span>
            </button>

            <div className="hidden md:flex items-center gap-2 pl-2 border-l border-slate-200">
              <div className="text-right">
                <div className="text-xs font-bold text-slate-900">{user.name}</div>
                <div className="text-[11px] text-slate-500">{user.email}</div>
              </div>
              <button
                onClick={handleLogout}
                title="Sign out"
                className="p-2 rounded-xl text-slate-400 hover:text-rose-600 hover:bg-rose-50"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>

        <nav className="max-w-7xl mx-auto px-4 sm:px-6 flex items-center gap-1 overflow-x-auto pb-2.5">
          {NAV_ITEMS.map((item) => {
            const active = activeTab === item.id
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold whitespace-nowrap inline-flex items-center gap-1.5 transition ${
                  active
                    ? 'bg-slate-900 text-white shadow-sm'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <span
                  className={`w-4 h-4 rounded text-[10px] flex items-center justify-center font-mono ${
                    active ? 'bg-indigo-500 text-white' : 'bg-slate-200 text-slate-700'
                  }`}
                >
                  {item.step}
                </span>
                <item.icon className="w-3.5 h-3.5" />
                {item.label}
                {item.id === 'gap-report' && weakCount > 0 && (
                  <span className="ml-0.5 px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[10px]">
                    {weakCount}
                  </span>
                )}
              </button>
            )
          })}
        </nav>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-7">
        {loadingWorkspace && !gapReport ? (
          <div className="card-surface p-12 text-center text-sm text-slate-500">
            Loading diagnostic workspace...
          </div>
        ) : (
          <>
            {activeTab === 'upload' && (
              <Upload
                documents={documents}
                onRefresh={loadWorkspace}
                onNavigate={setActiveTab}
                userEmail={user.email}
              />
            )}
            {activeTab === 'topics' && (
              <TopicMap
                topics={topics}
                onRefresh={loadWorkspace}
                onStartQuizForTopic={handleStartQuizForTopic}
                onOpenChat={handleOpenChat}
              />
            )}
            {activeTab === 'quiz' && (
              <Quiz
                topics={topics}
                pendingTopicId={pendingQuizTopicId}
                onClearPendingTopic={() => setPendingQuizTopicId(null)}
                onQuizSubmitted={loadWorkspace}
                onNavigate={setActiveTab}
              />
            )}
            {activeTab === 'gap-report' && (
              <GapReport
                gapReport={gapReport}
                onStartQuizForTopic={handleStartQuizForTopic}
                onOpenChat={handleOpenChat}
                onNavigate={setActiveTab}
              />
            )}
            {activeTab === 'plan' && (
              <RevisionPlan
                planData={planData}
                onRefreshPlan={loadWorkspace}
                onStartQuizForTopic={handleStartQuizForTopic}
                onOpenChat={handleOpenChat}
                onNavigate={setActiveTab}
              />
            )}
            {activeTab === 'progress' && <Dashboard progress={progress} />}
            {activeTab === 'architecture' && (
              <Architecture llmStatus={llmStatus} onLlmUpdated={setLlmStatus} />
            )}
          </>
        )}
      </main>

      <TopicChat
        isOpen={chatOpen}
        onClose={() => setChatOpen(false)}
        topics={topics}
        initialTopic={chatTopic}
      />
    </div>
  )
}
