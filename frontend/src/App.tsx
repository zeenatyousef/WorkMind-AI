import React, { useState, useEffect, useRef } from 'react';
import { 
  Brain, MessageSquare, Clock, Folder, FileText, Settings, 
  LogOut, Plus, Play, Pause, Eye, EyeOff, AlertTriangle, 
  FileCode, UserCircle, ShieldAlert, Calendar, Info, 
  LayoutDashboard, RefreshCw
} from 'lucide-react';

const API_BASE = 'http://localhost:8000/api/v1';

export default function App() {
  const [token, setToken] = useState<string | null>(localStorage.getItem('token'));
  const [activeTab, setActiveTab] = useState<string>('dashboard');
  const [userEmail, setUserEmail] = useState<string>('');
  
  // Auth Form State
  const [isLogin, setIsLogin] = useState(true);
  const [emailInput, setEmailInput] = useState('');
  const [passwordInput, setPasswordInput] = useState('');
  const [authError, setAuthError] = useState('');

  // Core Data States
  const [projects, setProjects] = useState<any[]>([]);
  const [sessions, setSessions] = useState<any[]>([]);
  const [files, setFiles] = useState<any[]>([]);
  const [timelineEvents, setTimelineEvents] = useState<any[]>([]);
  const [settings, setSettings] = useState<any | null>(null);
  
  // Active Session State
  const [activeSession, setActiveSession] = useState<any | null>(null);
  const [sessionTimer, setSessionTimer] = useState<number>(0);
  const [selectedProjectId, setSelectedProjectId] = useState<string>('');
  const timerRef = useRef<any>(null);

  // Inspector State
  const [inspectSession, setInspectSession] = useState<any | null>(null);

  // Chat States
  const [conversations, setConversations] = useState<any[]>([]);
  const [activeConvoId, setActiveConvoId] = useState<string | null>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [activeSources, setActiveSources] = useState<any[]>([]);



  // Project creation
  const [newProjName, setNewProjName] = useState('');
  const [newProjDesc, setNewProjDesc] = useState('');
  const [newProjPath, setNewProjPath] = useState('');

  // API Key input
  const [geminiKeyInput, setGeminiKeyInput] = useState('');
  const [showKey, setShowKey] = useState(false);

  // Load User Configuration and data
  useEffect(() => {
    if (token) {
      localStorage.setItem('token', token);
      fetchUserData();
      fetchProjects();
      fetchSessions();
      fetchFiles();
      fetchTimelineEvents();
      fetchUserSettings();
      fetchConversations();
    } else {
      localStorage.removeItem('token');
      stopLocalTimer();
    }
  }, [token]);

  // Sync Timer for Active Session
  useEffect(() => {
    if (activeSession && activeSession.status === 'ACTIVE') {
      const startSec = Math.floor((Date.now() - new Date(activeSession.started_at).getTime()) / 1000) - activeSession.pause_duration;
      setSessionTimer(startSec > 0 ? startSec : 0);
      
      timerRef.current = setInterval(() => {
        setSessionTimer(prev => prev + 1);
      }, 1000);
    } else {
      stopLocalTimer();
    }
    return () => stopLocalTimer();
  }, [activeSession]);

  const stopLocalTimer = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  // Fetch API Helper with Auth Injection
  const apiFetch = async (endpoint: string, options: RequestInit = {}) => {
    const url = `${API_BASE}${endpoint}`;
    const headers: Record<string, string> = {
      'Authorization': `Bearer ${token}`
    };
    if (options.headers) {
      Object.assign(headers, options.headers);
    }
    if (!(options.body instanceof FormData) && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }
    
    const res = await fetch(url, { ...options, headers });
    if (res.status === 401) {
      setToken(null);
      throw new Error("Session expired.");
    }
    return res;
  };

  const fetchUserData = async () => {
    try {
      const res = await apiFetch('/auth/me');
      if (res.ok) {
        const data = await res.json();
        setUserEmail(data.email);
      }
    } catch (e) { console.error(e); }
  };

  const fetchProjects = async () => {
    try {
      const res = await apiFetch('/projects/');
      if (res.ok) {
        const data = await res.json();
        setProjects(data);
        if (data.length > 0 && !selectedProjectId) {
          setSelectedProjectId(data[0].id);
        }
      }
    } catch (e) { console.error(e); }
  };

  const fetchSessions = async () => {
    try {
      const res = await apiFetch('/sessions/');
      if (res.ok) {
        const data = await res.json();
        setSessions(data);
        // Sync active session if running
        const active = data.find((s: any) => s.status === 'ACTIVE' || s.status === 'PAUSED');
        if (active) {
          setActiveSession(active);
        } else {
          setActiveSession(null);
        }
      }
    } catch (e) { console.error(e); }
  };

  const fetchFiles = async () => {
    try {
      // Get all projects files
      const res = await apiFetch('/projects/');
      if (res.ok) {
        const projs = await res.json();
        const allFiles = projs.flatMap((p: any) => 
          (p.files || []).map((f: any) => ({ ...f, project_name: p.name }))
        );
        setFiles(allFiles);
      }
    } catch (e) { console.error(e); }
  };

  const fetchTimelineEvents = async () => {
    try {
      const res = await apiFetch('/activities/timeline');
      if (res.ok) setTimelineEvents(await res.json());
    } catch (e) { console.error(e); }
  };

  const fetchUserSettings = async () => {
    try {
      const res = await apiFetch('/settings/');
      if (res.ok) setSettings(await res.json());
    } catch (e) { console.error(e); }
  };

  const fetchConversations = async () => {
    try {
      const res = await apiFetch('/chat/conversations');
      if (res.ok) setConversations(await res.json());
    } catch (e) { console.error(e); }
  };

  const loadConversationMessages = async (convoId: string) => {
    setActiveConvoId(convoId);
    try {
      const res = await apiFetch(`/chat/conversations/${convoId}/messages`);
      if (res.ok) setMessages(await res.json());
    } catch (e) { console.error(e); }
  };

  // Auth Operations
  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError('');
    try {
      if (isLogin) {
        const formData = new URLSearchParams();
        formData.append('username', emailInput);
        formData.append('password', passwordInput);

        const res = await fetch(`${API_BASE}/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: formData
        });

        if (res.ok) {
          const data = await res.json();
          setToken(data.access_token);
        } else {
          const err = await res.json();
          setAuthError(err.detail || "Credentials invalid.");
        }
      } else {
        const res = await fetch(`${API_BASE}/auth/signup`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: emailInput, password: passwordInput })
        });

        if (res.ok) {
          setIsLogin(true);
          setAuthError("Signup successful! Please log in.");
        } else {
          const err = await res.json();
          setAuthError(err.detail || "Registration failed.");
        }
      }
    } catch (e) {
      setAuthError("Could not connect to database server.");
    }
  };

  // --- Session Control Actions ---
  const handleStartSession = async () => {
    if (!selectedProjectId) return;
    try {
      const res = await apiFetch('/sessions/start', {
        method: 'POST',
        body: JSON.stringify({ project_id: selectedProjectId })
      });
      if (res.ok) {
        const data = await res.json();
        setActiveSession(data);
        fetchSessions();
        fetchTimelineEvents();
      }
    } catch (e) { console.error(e); }
  };

  const handlePauseSession = async () => {
    if (!activeSession) return;
    try {
      const res = await apiFetch(`/sessions/${activeSession.id}/pause`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setActiveSession(data);
        fetchSessions();
        fetchTimelineEvents();
      }
    } catch (e) { console.error(e); }
  };

  const handleResumeSession = async () => {
    if (!activeSession) return;
    try {
      const res = await apiFetch(`/sessions/${activeSession.id}/resume`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setActiveSession(data);
        fetchSessions();
        fetchTimelineEvents();
      }
    } catch (e) { console.error(e); }
  };

  const handleEndSession = async () => {
    if (!activeSession) return;
    try {
      const res = await apiFetch(`/sessions/${activeSession.id}/end`, { method: 'POST' });
      if (res.ok) {
        setActiveSession(null);
        stopLocalTimer();
        setSessionTimer(0);
        fetchSessions();
        fetchTimelineEvents();
        fetchFiles();
      }
    } catch (e) { console.error(e); }
  };

  // Inspector Loader
  const handleInspectSession = async (sessId: string) => {
    try {
      const res = await apiFetch(`/sessions/${sessId}`);
      if (res.ok) {
        setInspectSession(await res.json());
      }
    } catch (e) { console.error(e); }
  };

  // Chat Actions
  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!chatInput.trim()) return;

    const userMsg = { role: 'user', content: chatInput, created_at: new Date().toISOString() };
    setMessages(prev => [...prev, userMsg]);
    const originalInput = chatInput;
    setChatInput('');
    setChatLoading(true);

    try {
      const res = await apiFetch('/chat/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: originalInput,
          conversation_id: activeConvoId
        })
      });

      if (res.ok) {
        const data = await res.json();
        setActiveConvoId(data.conversation_id);
        
        const assistantMsg = {
          role: 'assistant',
          content: data.answer,
          sources: data.sources,
          created_at: new Date().toISOString()
        };
        setMessages(prev => [...prev, assistantMsg]);
        setActiveSources(data.sources);
        fetchConversations();
      }
    } catch (e) {
      console.error(e);
    } finally {
      setChatLoading(false);
    }
  };



  // Project Creation Action
  const handleCreateProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newProjName.trim()) return;

    try {
      const res = await apiFetch('/projects/', {
        method: 'POST',
        body: JSON.stringify({
          name: newProjName,
          description: newProjDesc,
          root_path: newProjPath
        })
      });

      if (res.ok) {
        setNewProjName('');
        setNewProjDesc('');
        setNewProjPath('');
        fetchProjects();
      }
    } catch (e) { console.error(e); }
  };

  // Update Settings
  const handleUpdateSettings = async (updates: any) => {
    try {
      const res = await apiFetch('/settings/', {
        method: 'PATCH',
        body: JSON.stringify(updates)
      });
      if (res.ok) {
        setSettings(await res.json());
      }
    } catch (e) { console.error(e); }
  };

  // Delete All Stored Data
  const handlePurgeAllData = async () => {
    if (!window.confirm("ARE YOU SURE? This will permanently delete all your projects, session timelines, files metrics, and work summaries.")) return;
    try {
      const res = await apiFetch('/privacy/purge', { method: 'POST' });
      if (res.ok || res.status === 404) {
        alert("All memories deleted successfully.");
        setActiveSession(null);
        stopLocalTimer();
        setSessionTimer(0);
        fetchProjects();
        fetchSessions();
        fetchFiles();
        fetchTimelineEvents();
        setConversations([]);
        setMessages([]);
        setActiveConvoId(null);
      }
    } catch (e) { console.error(e); }
  };

  const handleSaveGeminiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!geminiKeyInput.trim()) return;
    
    await handleUpdateSettings({
      api_keys: {
        gemini: geminiKeyInput
      }
    });
    setGeminiKeyInput('');
    alert("Gemini key encrypted and saved.");
  };

  const formatTimer = (sec: number) => {
    const hrs = Math.floor(sec / 3600);
    const mins = Math.floor((sec % 3600) / 60);
    const secs = sec % 60;
    return `${hrs.toString().padStart(2, '0')}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  const logOut = () => {
    setToken(null);
    localStorage.removeItem('token');
  };

  // --- Auth Render ---
  if (!token) {
    return (
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        height: '100vh', width: '100vw', background: 'radial-gradient(circle at top, #1E293B 0%, #0F172A 100%)'
      }}>
        <div className="card fade-in" style={{ width: '400px', padding: '32px', border: '1px solid hsl(var(--border-color))' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px', justifyContent: 'center', marginBottom: '24px' }}>
            <Brain style={{ color: 'hsl(var(--primary))', width: '36px', height: '36px' }} />
            <h2 style={{ fontSize: '24px', fontWeight: '700' }}>WorkMind AI</h2>
          </div>
          
          <h3 style={{ fontSize: '18px', marginBottom: '16px', textAlign: 'center', color: 'hsl(var(--text-secondary))' }}>
            {isLogin ? "Unlock Your Work Memory" : "Create WorkMind Vault"}
          </h3>

          <form onSubmit={handleAuth} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <div>
              <label style={{ display: 'block', fontSize: '12px', marginBottom: '6px', color: 'hsl(var(--text-secondary))' }}>Email Address</label>
              <input 
                type="email" 
                className="input-field" 
                placeholder="your.name@workmind.com"
                value={emailInput}
                onChange={e => setEmailInput(e.target.value)}
                required
              />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '12px', marginBottom: '6px', color: 'hsl(var(--text-secondary))' }}>Password</label>
              <input 
                type="password" 
                className="input-field" 
                placeholder="••••••••"
                value={passwordInput}
                onChange={e => setPasswordInput(e.target.value)}
                required
              />
            </div>

            {authError && (
              <div style={{ display: 'flex', gap: '8px', padding: '8px 12px', background: 'hsl(var(--error) / 0.1)', color: 'hsl(var(--error))', borderRadius: '4px', fontSize: '13px' }}>
                <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
                <span>{authError}</span>
              </div>
            )}

            <button type="submit" className="btn btn-primary" style={{ width: '100%', marginTop: '8px' }}>
              {isLogin ? "Start Working" : "Initialize"}
            </button>
          </form>

          <p style={{ marginTop: '20px', fontSize: '13px', textAlign: 'center', color: 'hsl(var(--text-muted))' }}>
            {isLogin ? "New user?" : "Already registered?"}{' '}
            <span 
              onClick={() => { setIsLogin(!isLogin); setAuthError(''); }}
              style={{ color: 'hsl(var(--primary))', cursor: 'pointer', fontWeight: '500' }}
            >
              {isLogin ? "Create accounts" : "Sign In"}
            </span>
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="app-container">
      {/* Sidebar navigation */}
      <div className="sidebar">
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '24px', paddingLeft: '8px' }}>
          <Brain style={{ color: 'hsl(var(--primary))', width: '28px', height: '28px' }} />
          <h2 style={{ fontSize: '18px', fontWeight: '700' }}>WorkMind AI</h2>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '8px 12px', background: 'hsl(var(--bg-card))', borderRadius: '8px', marginBottom: '20px' }}>
          <UserCircle size={20} style={{ color: 'hsl(var(--primary))' }} />
          <span style={{ fontSize: '13px', fontWeight: '500', color: 'hsl(var(--text-secondary))', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {userEmail}
          </span>
        </div>

        <nav>
          <ul className="nav-list">
            <li>
              <div 
                className={`nav-item ${activeTab === 'dashboard' ? 'active' : ''}`}
                onClick={() => setActiveTab('dashboard')}
              >
                <LayoutDashboard size={18} />
                Dashboard
              </div>
            </li>
            <li>
              <div 
                className={`nav-item ${activeTab === 'sessions' ? 'active' : ''}`}
                onClick={() => setActiveTab('sessions')}
              >
                <Calendar size={18} />
                Sessions Log
              </div>
            </li>
            <li>
              <div 
                className={`nav-item ${activeTab === 'timeline' ? 'active' : ''}`}
                onClick={() => setActiveTab('timeline')}
              >
                <Clock size={18} />
                Timeline Audits
              </div>
            </li>
            <li>
              <div 
                className={`nav-item ${activeTab === 'projects' ? 'active' : ''}`}
                onClick={() => setActiveTab('projects')}
              >
                <Folder size={18} />
                Projects Hub
              </div>
            </li>
            <li>
              <div 
                className={`nav-item ${activeTab === 'files' ? 'active' : ''}`}
                onClick={() => setActiveTab('files')}
              >
                <FileText size={18} />
                Files Registry
              </div>
            </li>
            <li>
              <div 
                className={`nav-item ${activeTab === 'chat' ? 'active' : ''}`}
                onClick={() => setActiveTab('chat')}
              >
                <MessageSquare size={18} />
                Work Memory AI
              </div>
            </li>
            <li>
              <div 
                className={`nav-item ${activeTab === 'settings' ? 'active' : ''}`}
                onClick={() => setActiveTab('settings')}
              >
                <Settings size={18} />
                Exclusions & Privacy
              </div>
            </li>
          </ul>
        </nav>

        <button 
          onClick={logOut}
          className="btn btn-secondary" 
          style={{ width: '100%', marginTop: 'auto', gap: '8px' }}
        >
          <LogOut size={16} />
          Lock Session
        </button>
      </div>

      {/* Main Panel Content */}
      <div className="main-content">
        
        {/* TAB 1: WORKMIND DASHBOARD (START / PAUSE SESSION PANEL) */}
        {activeTab === 'dashboard' && (
          <div className="fade-in" style={{ padding: '24px', overflowY: 'auto', flexGrow: 1, display: 'flex', flexDirection: 'column', gap: '24px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <h1>WorkMemory Control Console</h1>
                <p style={{ color: 'hsl(var(--text-secondary))', fontSize: '14px', marginTop: '4px' }}>Start explicit session monitoring boundaries.</p>
              </div>
              <button 
                onClick={() => { fetchProjects(); fetchSessions(); fetchFiles(); }}
                className="btn btn-secondary"
              >
                <RefreshCw size={16} /> Sync Console
              </button>
            </div>

            {/* Session Controller Panel */}
            <div className="card" style={{ padding: '32px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '24px', borderLeft: '4px solid hsl(var(--primary))', background: 'hsl(var(--bg-card-hover))' }}>
              
              {!activeSession ? (
                // NO SESSION ACTIVE STATE (IDLE)
                <>
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px' }}>
                    <div style={{ width: '12px', height: '12px', borderRadius: '50%', background: 'hsl(var(--text-muted))' }}></div>
                    <h2 style={{ fontSize: '20px', fontWeight: '700' }}>Ready to Start Work Session</h2>
                    <p style={{ color: 'hsl(var(--text-secondary))', fontSize: '13px', textAlign: 'center', maxWidth: '400px' }}>
                      Select a project context folder below. All filesystem modifications and application focuses will be recorded explicitly.
                    </p>
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', width: '320px' }}>
                    <label style={{ fontSize: '12px', color: 'hsl(var(--text-muted))', fontWeight: '500' }}>SELECT PROJECT CONTEXT</label>
                    <select 
                      className="input-field"
                      value={selectedProjectId}
                      onChange={e => setSelectedProjectId(e.target.value)}
                    >
                      {projects.length === 0 ? (
                        <option value="">No projects registered...</option>
                      ) : (
                        projects.map(p => (
                          <option key={p.id} value={p.id}>{p.name} ({p.root_path})</option>
                        ))
                      )}
                    </select>
                  </div>

                  <button 
                    onClick={handleStartSession}
                    disabled={projects.length === 0 || !selectedProjectId}
                    className="btn btn-primary"
                    style={{ padding: '14px 28px', fontSize: '15px', fontWeight: '600', gap: '10px', background: 'hsl(var(--success))', boxShadow: '0 0 16px hsl(var(--success) / 0.25)' }}
                  >
                    <Play size={18} /> 🟢 START SESSION
                  </button>
                </>
              ) : (
                // SESSION ACTIVE OR PAUSED STATE
                <>
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <span className="pulse" style={{ 
                        width: '10px', height: '10px', borderRadius: '50%', 
                        background: activeSession.status === 'ACTIVE' ? 'hsl(var(--success))' : 'hsl(var(--warning))' 
                      }}></span>
                      <span style={{ 
                        fontSize: '13px', fontWeight: '700', 
                        color: activeSession.status === 'ACTIVE' ? 'hsl(var(--success))' : 'hsl(var(--warning))' 
                      }}>
                        {activeSession.status === 'ACTIVE' ? "🟢 SESSION ACTIVE" : "⏸ SESSION PAUSED"}
                      </span>
                    </div>
                    <h2 style={{ fontSize: '22px', fontWeight: '700' }}>
                      Project: {projects.find(p => p.id === activeSession.project_id)?.name || "Smart Farmer"}
                    </h2>
                    <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))', fontFamily: 'var(--font-mono)' }}>
                      Session ID: {activeSession.id.slice(0, 8)}
                    </span>
                  </div>

                  {/* Timer Display */}
                  <div style={{ fontSize: '48px', fontWeight: '800', fontFamily: 'var(--font-mono)', color: 'hsl(var(--text-primary))', letterSpacing: '-0.03em' }}>
                    {formatTimer(sessionTimer)}
                  </div>

                  {/* Stats counters */}
                  <div style={{ display: 'flex', gap: '24px', background: 'hsl(var(--bg-card))', padding: '16px 32px', borderRadius: '12px', border: '1px solid hsl(var(--border-color))' }}>
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                      <span style={{ fontSize: '20px', fontWeight: '700' }}>{activeSession.files_count || 0}</span>
                      <span style={{ fontSize: '11px', color: 'hsl(var(--text-muted))', fontWeight: '600' }}>FILES</span>
                    </div>
                    <div style={{ width: '1px', background: 'hsl(var(--border-color))' }}></div>
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                      <span style={{ fontSize: '20px', fontWeight: '700' }}>{activeSession.applications_count || 0}</span>
                      <span style={{ fontSize: '11px', color: 'hsl(var(--text-muted))', fontWeight: '600' }}>APPS</span>
                    </div>
                    <div style={{ width: '1px', background: 'hsl(var(--border-color))' }}></div>
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                      <span style={{ fontSize: '20px', fontWeight: '700' }}>{activeSession.event_count || 0}</span>
                      <span style={{ fontSize: '11px', color: 'hsl(var(--text-muted))', fontWeight: '600' }}>EVENTS</span>
                    </div>
                  </div>

                  {/* Session Control Buttons */}
                  <div style={{ display: 'flex', gap: '16px' }}>
                    {activeSession.status === 'ACTIVE' ? (
                      <button onClick={handlePauseSession} className="btn btn-secondary" style={{ padding: '12px 24px', gap: '8px' }}>
                        <Pause size={16} /> PAUSE MONITOR
                      </button>
                    ) : (
                      <button onClick={handleResumeSession} className="btn btn-primary" style={{ padding: '12px 24px', gap: '8px', background: 'hsl(var(--success))' }}>
                        <Play size={16} /> RESUME MONITOR
                      </button>
                    )}

                    <button 
                      onClick={handleEndSession}
                      className="btn btn-danger" 
                      style={{ padding: '12px 24px', gap: '8px', fontWeight: '600' }}
                    >
                      <LogOut size={16} /> END SESSION
                    </button>
                  </div>
                </>
              )}

            </div>

            {/* Quick Metrics of Today's summary */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '16px' }}>
              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))' }}>Completed Sessions</span>
                <span style={{ fontSize: '28px', fontWeight: '700' }}>
                  {sessions.filter(s => s.status === 'COMPLETED').length}
                </span>
              </div>
              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))' }}>Total Tracked Files</span>
                <span style={{ fontSize: '28px', fontWeight: '700' }}>{files.length}</span>
              </div>
              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))' }}>Registered Projects</span>
                <span style={{ fontSize: '28px', fontWeight: '700' }}>{projects.length}</span>
              </div>
              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))' }}>Timeline Activity Logs</span>
                <span style={{ fontSize: '28px', fontWeight: '700' }}>{timelineEvents.length}</span>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: SESSIONS LOG (AI SESSION SUMMARY & TIMELINE REVIEW) */}
        {activeTab === 'sessions' && (
          <div className="fade-in" style={{ padding: '24px', overflowY: 'auto', flexGrow: 1, display: 'flex', flexDirection: 'column', gap: '24px' }}>
            <div>
              <h1>Sessions History Log</h1>
              <p style={{ color: 'hsl(var(--text-secondary))', fontSize: '14px', marginTop: '4px' }}>Review past work session summaries and chronological timeline evidence.</p>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: '20px', alignItems: 'flex-start' }}>
              {/* Left Column: Sessions List */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <h3>Sessions List</h3>
                {sessions.length === 0 ? (
                  <div style={{ textAlign: 'center', padding: '40px', color: 'hsl(var(--text-muted))', border: '1px dashed hsl(var(--border-color))', borderRadius: '10px' }}>
                    No sessions completed yet. Click "Start Session" in the Dashboard.
                  </div>
                ) : (
                  sessions.map(s => (
                    <div 
                      key={s.id} 
                      onClick={() => handleInspectSession(s.id)}
                      className="card" 
                      style={{ 
                        cursor: 'pointer',
                        borderColor: inspectSession?.id === s.id ? 'hsl(var(--primary))' : 'hsl(var(--border-color))',
                        background: inspectSession?.id === s.id ? 'hsl(var(--bg-card-hover))' : 'hsl(var(--bg-card))'
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                        <span style={{ fontSize: '14px', fontWeight: '700' }}>
                          Project: {projects.find(p => p.id === s.project_id)?.name || "Smart Farmer"}
                        </span>
                        <span style={{ fontSize: '11px', background: s.status === 'COMPLETED' ? 'hsl(var(--success) / 0.15)' : 'hsl(var(--warning) / 0.15)', color: s.status === 'COMPLETED' ? 'hsl(var(--success))' : 'hsl(var(--warning))', padding: '2px 6px', borderRadius: '4px', fontWeight: '600' }}>
                          {s.status}
                        </span>
                      </div>
                      
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', color: 'hsl(var(--text-muted))' }}>
                        <span>Started: {new Date(s.started_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                        <span>Duration: {Math.round(s.duration / 60)} mins</span>
                      </div>
                    </div>
                  ))
                )}
              </div>

              {/* Right Column: Inspector Details */}
              <div className="card" style={{ minHeight: '300px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
                {inspectSession ? (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid hsl(var(--border-color))', paddingBottom: '12px' }}>
                      <div>
                        <h2>Session Details</h2>
                        <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))', fontFamily: 'var(--font-mono)' }}>
                          ID: {inspectSession.id}
                        </span>
                      </div>
                      <button onClick={() => setInspectSession(null)} className="btn btn-secondary" style={{ padding: '4px 10px', fontSize: '12px' }}>
                        Close
                      </button>
                    </div>

                    {/* AI Work Summary Block */}
                    <div style={{ background: 'hsl(var(--bg-sidebar))', padding: '16px', borderRadius: '8px', border: '1px solid hsl(var(--border-color))' }}>
                      <h4 style={{ fontSize: '12px', color: 'hsl(var(--primary))', fontWeight: '700', letterSpacing: '0.05em', marginBottom: '8px' }}>AI WORK SUMMARY</h4>
                      <p style={{ fontSize: '14px', lineHeight: '1.5' }}>
                        {inspectSession.summary?.summary_text || "Summarization pending or no summary generated."}
                      </p>
                    </div>

                    {/* Timeline Events within this session */}
                    <div>
                      <h4 style={{ fontSize: '12px', color: 'hsl(var(--text-muted))', fontWeight: '700', letterSpacing: '0.05em', marginBottom: '10px' }}>SESSION TIMELINE LOG</h4>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', maxHeight: '300px', overflowY: 'auto' }}>
                        {inspectSession.events && inspectSession.events.length > 0 ? (
                          inspectSession.events.map((ev: any) => {
                            const timeStr = new Date(ev.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
                            return (
                              <div key={ev.id} style={{ display: 'flex', gap: '12px', fontSize: '13px', padding: '6px 10px', background: 'hsl(var(--bg-card))', borderRadius: '4px' }}>
                                <span style={{ fontFamily: 'var(--font-mono)', color: 'hsl(var(--primary))', flexShrink: 0 }}>{timeStr}</span>
                                <div>
                                  <span style={{ fontWeight: '600' }}>{ev.event_type}: </span>
                                  {ev.event_type.includes("APP_") ? (
                                    <span>Focused {ev.application}</span>
                                  ) : ev.event_type.includes("FILE_") ? (
                                    <span>{ev.file_name} ({ev.file_path})</span>
                                  ) : (
                                    <span>{ev.metadata_json?.message || "Trigger action"}</span>
                                  )}
                                </div>
                              </div>
                            );
                          })
                        ) : (
                          <div style={{ color: 'hsl(var(--text-muted))', fontSize: '13px' }}>No events recorded for this session.</div>
                        )}
                      </div>
                    </div>
                  </>
                ) : (
                  <div style={{ margin: 'auto', textAlign: 'center', color: 'hsl(var(--text-muted))' }}>
                    <Info size={40} style={{ margin: '0 auto 12px', color: 'hsl(var(--border-color))' }} />
                    <h3>No Session Selected</h3>
                    <p style={{ fontSize: '13px', marginTop: '6px' }}>Click on a session card in the list to review detailed metrics, AI summaries, and focused timeline events.</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: TIMELINE AUDITS (ALL EVENTS ACCUMULATION) */}
        {activeTab === 'timeline' && (
          <div className="fade-in" style={{ padding: '24px', overflowY: 'auto', flexGrow: 1, display: 'flex', flexDirection: 'column', gap: '24px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <h1>Timeline Audit Logs</h1>
                <p style={{ color: 'hsl(var(--text-secondary))', fontSize: '14px', marginTop: '4px' }}>Complete historical register of application focus and file modification notifications.</p>
              </div>
              <button onClick={fetchTimelineEvents} className="btn btn-secondary">
                <RefreshCw size={16} /> Sync logs
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {timelineEvents.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '40px', color: 'hsl(var(--text-muted))' }}>
                  No activity events found. Start a work session in the Dashboard to record filesystem saves and application focused window transitions.
                </div>
              ) : (
                timelineEvents.map(e => (
                  <div key={e.id} className="card" style={{ display: 'flex', justifyItems: 'center', justifyContent: 'space-between', padding: '14px 20px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                      <Clock size={16} style={{ color: 'hsl(var(--primary))' }} />
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                        <span style={{ fontSize: '14px', fontWeight: '600' }}>
                          Event: {e.event_type}
                        </span>
                        {e.application && (
                          <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))' }}>
                            Application: {e.application} {e.process_name ? `(${e.process_name})` : ''}
                          </span>
                        )}
                        {e.file_path && (
                          <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))', fontFamily: 'var(--font-mono)' }}>
                            File: {e.file_path}
                          </span>
                        )}
                      </div>
                    </div>
                    <span style={{ fontSize: '12px', color: 'hsl(var(--text-secondary))' }}>
                      {new Date(e.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {/* TAB 4: PROJECTS HUB */}
        {activeTab === 'projects' && (
          <div className="fade-in" style={{ padding: '24px', overflowY: 'auto', flexGrow: 1, display: 'flex', flexDirection: 'column', gap: '24px' }}>
            <div>
              <h1>Projects Hub</h1>
              <p style={{ color: 'hsl(var(--text-secondary))', fontSize: '14px', marginTop: '4px' }}>Manage workspace folders contexts and associate files saving.</p>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px' }}>
              {/* Project Creation Form */}
              <div className="card" style={{ height: 'fit-content' }}>
                <h3 style={{ marginBottom: '14px' }}>Create Workspace Project</h3>
                <form onSubmit={handleCreateProject} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', marginBottom: '6px', color: 'hsl(var(--text-muted))' }}>Project Context Name</label>
                    <input 
                      type="text" 
                      className="input-field" 
                      placeholder="e.g. Smart Farmer" 
                      value={newProjName}
                      onChange={e => setNewProjName(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', marginBottom: '6px', color: 'hsl(var(--text-muted))' }}>Project Description</label>
                    <input 
                      type="text" 
                      className="input-field" 
                      placeholder="Brief details..." 
                      value={newProjDesc}
                      onChange={e => setNewProjDesc(e.target.value)}
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', marginBottom: '6px', color: 'hsl(var(--text-muted))' }}>Workspace Root Directory Path</label>
                    <input 
                      type="text" 
                      className="input-field" 
                      placeholder="e.g. C:/Projects/SmartFarmer" 
                      value={newProjPath}
                      onChange={e => setNewProjPath(e.target.value)}
                      required
                    />
                  </div>
                  <button type="submit" className="btn btn-primary" style={{ alignSelf: 'flex-start' }}>
                    Create Project
                  </button>
                </form>
              </div>

              {/* Projects List */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <h3>Active Projects</h3>
                {projects.length === 0 ? (
                  <div style={{ textAlign: 'center', padding: '40px', color: 'hsl(var(--text-muted))', border: '1px dashed hsl(var(--border-color))', borderRadius: '10px' }}>
                    No projects registered yet.
                  </div>
                ) : (
                  projects.map(p => (
                    <div key={p.id} className="card">
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                        <h4>{p.name}</h4>
                        <span style={{ fontSize: '12px', color: 'hsl(var(--text-muted))', fontFamily: 'var(--font-mono)' }}>{p.root_path}</span>
                      </div>
                      <p style={{ fontSize: '13px', color: 'hsl(var(--text-secondary))' }}>{p.description}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* TAB 5: FILES REGISTRY */}
        {activeTab === 'files' && (
          <div className="fade-in" style={{ padding: '24px', overflowY: 'auto', flexGrow: 1, display: 'flex', flexDirection: 'column', gap: '24px' }}>
            <div>
              <h1>Files Registry</h1>
              <p style={{ color: 'hsl(var(--text-secondary))', fontSize: '14px', marginTop: '4px' }}>Audited listing of registered file metadata modified during tracking sessions.</p>
            </div>

            <div className="card">
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', textAlign: 'left' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid hsl(var(--border-color))', color: 'hsl(var(--text-muted))' }}>
                    <th style={{ padding: '10px 8px' }}>File Name</th>
                    <th style={{ padding: '10px 8px' }}>Project Context</th>
                    <th style={{ padding: '10px 8px' }}>Path</th>
                    <th style={{ padding: '10px 8px' }}>Last Audited modified</th>
                  </tr>
                </thead>
                <tbody>
                  {files.length === 0 ? (
                    <tr>
                      <td colSpan={4} style={{ textAlign: 'center', padding: '30px', color: 'hsl(var(--text-muted))' }}>
                        No files modifications logged yet. Start a session and save workspace files to populate the registry.
                      </td>
                    </tr>
                  ) : (
                    files.map((f, idx) => (
                      <tr key={idx} style={{ borderBottom: '1px solid hsl(var(--border-color))' }}>
                        <td style={{ padding: '12px 8px', fontWeight: '600' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <FileCode size={14} style={{ color: 'hsl(var(--primary))' }} />
                            {f.name}
                          </div>
                        </td>
                        <td style={{ padding: '12px 8px' }}>{f.project_name}</td>
                        <td style={{ padding: '12px 8px', fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'hsl(var(--text-secondary))' }}>{f.path}</td>
                        <td style={{ padding: '12px 8px', color: 'hsl(var(--text-secondary))' }}>
                          {f.last_modified_at ? new Date(f.last_modified_at).toLocaleString() : 'Pending monitor...'}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 6: AI WORK MEMORY CHAT ASSISTANT */}
        {activeTab === 'chat' && (
          <div style={{ display: 'flex', flexGrow: 1, overflow: 'hidden' }}>
            {/* Conversations sidebar */}
            <div style={{ width: '220px', borderRight: '1px solid hsl(var(--border-color))', display: 'flex', flexDirection: 'column', padding: '16px', background: 'hsl(var(--bg-sidebar))', flexShrink: 0 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
                <span style={{ fontSize: '12px', fontWeight: '600', color: 'hsl(var(--text-muted))', letterSpacing: '0.05em' }}>PREVIOUS CONVERSATIONS</span>
                <button 
                  onClick={() => { setActiveConvoId(null); setMessages([]); setActiveSources([]); }}
                  className="btn btn-secondary" 
                  style={{ padding: '4px', borderRadius: '4px' }}
                  title="New Chat"
                >
                  <Plus size={14} />
                </button>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', overflowY: 'auto', flexGrow: 1 }}>
                {conversations.map(c => (
                  <div 
                    key={c.id}
                    onClick={() => loadConversationMessages(c.id)}
                    style={{
                      padding: '10px 12px',
                      borderRadius: '6px',
                      fontSize: '13px',
                      cursor: 'pointer',
                      background: activeConvoId === c.id ? 'hsl(var(--bg-card))' : 'transparent',
                      color: activeConvoId === c.id ? 'hsl(var(--text-primary))' : 'hsl(var(--text-secondary))',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      borderLeft: activeConvoId === c.id ? '2px solid hsl(var(--primary))' : 'none'
                    }}
                  >
                    {c.title}
                  </div>
                ))}
              </div>
            </div>

            {/* Chat View Frame */}
            <div style={{ flexGrow: 1, display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
              <div className="header-panel">
                <h3>WorkMind AI Chat</h3>
                {activeSources.length > 0 && (
                  <span style={{ fontSize: '13px', color: 'hsl(var(--text-muted))' }}>
                    Grounded in {activeSources.length} session facts
                  </span>
                )}
              </div>

              {/* Message Log */}
              <div style={{ flexGrow: 1, overflowY: 'auto', padding: '24px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
                {messages.length === 0 && (
                  <div style={{ margin: 'auto', textAlign: 'center', maxWidth: '400px', color: 'hsl(var(--text-muted))' }}>
                    <Brain size={48} style={{ margin: '0 auto 16px', color: 'hsl(var(--border-color))' }} />
                    <h3>Query WorkMind Memory</h3>
                    <p style={{ fontSize: '13px', marginTop: '8px', lineHeight: '1.4' }}>
                      Ask questions grounded in your session activity logs (e.g. *"What did I do today?"* or *"Summarize my last session on Smart Farmer"*).
                    </p>
                  </div>
                )}

                {messages.map((m, idx) => (
                  <div 
                    key={idx}
                    style={{
                      alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
                      maxWidth: '75%',
                      background: m.role === 'user' ? 'hsl(var(--primary) / 0.15)' : 'hsl(var(--bg-card))',
                      border: '1px solid',
                      borderColor: m.role === 'user' ? 'hsl(var(--primary) / 0.3)' : 'hsl(var(--border-color))',
                      borderRadius: '12px',
                      padding: '14px 18px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '8px',
                      animation: 'fadeIn 0.2s ease'
                    }}
                  >
                    <span style={{ fontSize: '11px', fontWeight: '600', color: m.role === 'user' ? 'hsl(var(--primary))' : 'hsl(var(--text-muted))' }}>
                      {m.role === 'user' ? 'YOU' : 'WORKMIND AI'}
                    </span>
                    <p style={{ fontSize: '14px', lineHeight: '1.5', whiteSpace: 'pre-wrap', color: 'hsl(var(--text-primary))' }}>
                      {m.content}
                    </p>
                    
                    {m.role === 'assistant' && m.sources && m.sources.length > 0 && (
                      <div style={{ borderTop: '1px solid hsl(var(--border-color))', paddingTop: '8px', marginTop: '8px' }}>
                        <span style={{ fontSize: '11px', fontWeight: '500', color: 'hsl(var(--text-muted))' }}>CITED SESSION EVIDENCE:</span>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '6px' }}>
                          {m.sources.map((s: any, sIdx: number) => (
                            <span 
                              key={sIdx} 
                              className="glass-panel"
                              style={{ padding: '3px 8px', borderRadius: '4px', fontSize: '12px', cursor: 'help' }}
                              title={s.snippet}
                            >
                              {s.name}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
                
                {chatLoading && (
                  <div style={{ alignSelf: 'flex-start', background: 'hsl(var(--bg-card))', border: '1px solid hsl(var(--border-color))', borderRadius: '12px', padding: '14px 18px', display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <RefreshCw size={16} style={{ animation: 'spin 1s linear infinite' }} />
                    <span style={{ fontSize: '13px', color: 'hsl(var(--text-secondary))' }}>Analyzing structured logs...</span>
                  </div>
                )}
              </div>

              {/* Chat Input Bar */}
              <form onSubmit={handleSendMessage} style={{ padding: '16px 24px', borderTop: '1px solid hsl(var(--border-color))', display: 'flex', gap: '12px' }}>
                <input 
                  type="text"
                  className="input-field"
                  placeholder="Ask queries regarding file logs and session summaries..."
                  value={chatInput}
                  onChange={e => setChatInput(e.target.value)}
                  disabled={chatLoading}
                />
                <button type="submit" className="btn btn-primary" disabled={chatLoading || !chatInput.trim()}>
                  Ask AI
                </button>
              </form>
            </div>
          </div>
        )}

        {/* TAB 7: SETTINGS & EXCLUSIONS */}
        {activeTab === 'settings' && (
          <div className="fade-in" style={{ padding: '24px', overflowY: 'auto', flexGrow: 1, display: 'flex', flexDirection: 'column', gap: '24px' }}>
            <div>
              <h1>Exclusions & Privacy</h1>
              <p style={{ color: 'hsl(var(--text-secondary))', fontSize: '14px', marginTop: '4px' }}>Manage directory exclusion blacklists and AI keys.</p>
            </div>

            {/* API key Setup */}
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <h3>Google Gemini API Credentials</h3>
              <p style={{ fontSize: '12px', color: 'hsl(var(--text-muted))', margin: 0 }}>
                By default the app uses the <code>GEMINI_API_KEY</code> set in <code>backend/.env</code>. The field
                below is only needed if you want to override that with a per-account key.
              </p>
              <form onSubmit={handleSaveGeminiKey} style={{ display: 'flex', gap: '12px', alignItems: 'flex-end' }}>
                <div style={{ flexGrow: 1 }}>
                  <label style={{ display: 'block', fontSize: '12px', marginBottom: '6px', color: 'hsl(var(--text-muted))' }}>Gemini API Key (AES-256 Encrypted in Database)</label>
                  <div style={{ position: 'relative' }}>
                    <input 
                      type={showKey ? "text" : "password"} 
                      className="input-field" 
                      placeholder="AIzaSy..." 
                      style={{ paddingRight: '40px' }}
                      value={geminiKeyInput}
                      onChange={e => setGeminiKeyInput(e.target.value)}
                    />
                    <button 
                      type="button"
                      onClick={() => setShowKey(!showKey)}
                      style={{ position: 'absolute', right: '10px', top: '10px', background: 'transparent', border: 'none', cursor: 'pointer', color: 'hsl(var(--text-muted))' }}
                    >
                      {showKey ? <EyeOff size={18} /> : <Eye size={18} />}
                    </button>
                  </div>
                </div>
                <button type="submit" className="btn btn-primary">
                  Save Key
                </button>
              </form>
              
              {settings?.api_keys_configured.includes("gemini") && (
                <span style={{ fontSize: '12px', color: 'hsl(var(--success))', fontWeight: '500' }}>✓ Gemini API key loaded and configured. Summarization is active.</span>
              )}
            </div>

            {/* Exclusions */}
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <h3>Exclusion Filters</h3>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px' }}>
                <div>
                  <h4 style={{ fontSize: '13px', color: 'hsl(var(--text-secondary))', marginBottom: '6px' }}>EXCLUDED DIRECTORY PATHS</h4>
                  <pre style={{ fontSize: '12px', whiteSpace: 'pre-wrap', maxHeight: '100px' }}>
                    {settings?.excluded_paths && settings.excluded_paths.length > 0 
                      ? settings.excluded_paths.join('\n') 
                      : "No folder exclusions defined."}
                  </pre>
                  
                  {/* Quick path addition */}
                  <form 
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const path = (e.target as any).elements.pathInput.value.trim();
                      if (!path) return;
                      const current = settings?.excluded_paths || [];
                      if (!current.includes(path)) {
                        await handleUpdateSettings({ excluded_paths: [...current, path] });
                      }
                      (e.target as any).reset();
                    }}
                    style={{ display: 'flex', gap: '8px', marginTop: '10px' }}
                  >
                    <input name="pathInput" type="text" className="input-field" placeholder="C:/Users/name/Secrets" style={{ fontSize: '12px', padding: '6px 10px' }} />
                    <button type="submit" className="btn btn-secondary" style={{ padding: '6px 12px', fontSize: '12px' }}>Exclude</button>
                  </form>
                </div>

                <div>
                  <h4 style={{ fontSize: '13px', color: 'hsl(var(--text-secondary))', marginBottom: '6px' }}>EXCLUDED PROCESS NAMES</h4>
                  <pre style={{ fontSize: '12px', whiteSpace: 'pre-wrap', maxHeight: '100px' }}>
                    {settings?.excluded_applications && settings.excluded_applications.length > 0 
                      ? settings.excluded_applications.join('\n') 
                      : "No application process exclusions defined."}
                  </pre>

                  {/* Quick app addition */}
                  <form 
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const appName = (e.target as any).elements.appInput.value.trim();
                      if (!appName) return;
                      const current = settings?.excluded_applications || [];
                      if (!current.includes(appName)) {
                        await handleUpdateSettings({ excluded_applications: [...current, appName] });
                      }
                      (e.target as any).reset();
                    }}
                    style={{ display: 'flex', gap: '8px', marginTop: '10px' }}
                  >
                    <input name="appInput" type="text" className="input-field" placeholder="1Password.exe" style={{ fontSize: '12px', padding: '6px 10px' }} />
                    <button type="submit" className="btn btn-secondary" style={{ padding: '6px 12px', fontSize: '12px' }}>Exclude</button>
                  </form>
                </div>
              </div>
            </div>

            {/* Database Purge Center */}
            <div className="card" style={{ border: '1px solid hsl(var(--error) / 0.3)', display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'hsl(var(--error))' }}>
                <ShieldAlert size={20} />
                <h3>Danger Zone</h3>
              </div>
              <p style={{ fontSize: '13px', color: 'hsl(var(--text-secondary))' }}>
                Purge all collected sessions, timeline event history, files registries, and project directory mappings from the local database. This action cannot be undone.
              </p>
              <button onClick={handlePurgeAllData} className="btn btn-danger" style={{ alignSelf: 'flex-start' }}>
                Purge All Work Memory Data
              </button>
            </div>
          </div>
        )}

      </div>
    </div>
  );
}
