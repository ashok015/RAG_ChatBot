import { useState, useEffect, useRef } from 'react'

// Simple inline html tag mapper for bold, italics, and inline code
const parseInline = (text) => {
  if (!text) return "";
  let html = text;
  // Bold: **text** -> <strong>text</strong>
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
  // Italics: *text* or _text_ -> <em>text</em>
  html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
  html = html.replace(/_(.*?)_/g, '<em>$1</em>');
  // Inline Code: `code` -> <code>code</code>
  html = html.replace(/`(.*?)`/g, '<code style="background:#f4f4f5; padding:2px 4px; border-radius:4px; font-family:monospace; font-size:0.85em;">$1</code>');
  return html;
};

const MarkdownRenderer = ({ text }) => {
  if (!text) return null;

  // Split text by newlines
  const blocks = text.split('\n');

  return (
    <div className="markdown-content">
      {blocks.map((block, idx) => {
        const trimmed = block.trim();
        if (!trimmed) {
          return <div key={idx} style={{ height: '8px' }} />;
        }

        // Headers: ### Topic
        if (trimmed.startsWith('### ')) {
          return <h4 key={idx} style={{ margin: '14px 0 6px 0', fontWeight: '600', fontSize: '0.95rem', color: 'var(--text-primary)' }} dangerouslySetInnerHTML={{ __html: parseInline(trimmed.substring(4)) }} />;
        }
        if (trimmed.startsWith('## ')) {
          return <h3 key={idx} style={{ margin: '18px 0 8px 0', fontWeight: '600', fontSize: '1.05rem', color: 'var(--text-primary)' }} dangerouslySetInnerHTML={{ __html: parseInline(trimmed.substring(3)) }} />;
        }
        if (trimmed.startsWith('# ')) {
          return <h2 key={idx} style={{ margin: '22px 0 10px 0', fontWeight: '700', fontSize: '1.15rem', color: 'var(--text-primary)' }} dangerouslySetInnerHTML={{ __html: parseInline(trimmed.substring(2)) }} />;
        }

        // Bullet lists: * or -
        if (trimmed.startsWith('* ') || trimmed.startsWith('- ')) {
          return (
            <ul key={idx} style={{ margin: '4px 0 4px 20px', padding: 0 }}>
              <li style={{ listStyleType: 'disc', margin: '4px 0', color: 'var(--text-primary)' }} dangerouslySetInnerHTML={{ __html: parseInline(trimmed.substring(2)) }} />
            </ul>
          );
        }

        // Numbered lists: 1. or 2.
        const numMatch = trimmed.match(/^(\d+)\.\s+(.*)$/);
        if (numMatch) {
          return (
            <ol key={idx} style={{ margin: '4px 0 4px 20px', padding: 0 }}>
              <li style={{ listStyleType: 'decimal', margin: '4px 0', color: 'var(--text-primary)' }} dangerouslySetInnerHTML={{ __html: parseInline(numMatch[2]) }} />
            </ol>
          );
        }

        // Paragraph
        return (
          <p key={idx} style={{ margin: '6px 0', lineHeight: '1.6', color: 'var(--text-primary)' }} dangerouslySetInnerHTML={{ __html: parseInline(block) }} />
        );
      })}
    </div>
  );
};

function App() {
  // Authentication states
  const [token, setToken] = useState(() => localStorage.getItem('pdf_token'))
  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem('pdf_user')
    try {
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })

  // Auth Form states
  const [authMode, setAuthMode] = useState('login')
  const [emailInput, setEmailInput] = useState('')
  const [usernameInput, setUsernameInput] = useState('')
  const [passwordInput, setPasswordInput] = useState('')
  const [codeInput, setCodeInput] = useState('')
  const [authError, setAuthError] = useState('')
  const [authLoading, setAuthLoading] = useState(false)

  // Chat state
  const [chats, setChats] = useState([])
  const [activeChatId, setActiveChatId] = useState('')

  const [question, setQuestion] = useState('')
  const [isSidebarOpen, setIsSidebarOpen] = useState(false)
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(() => {
    return localStorage.getItem('pdf_sidebar_collapsed') === 'true'
  })

  useEffect(() => {
    localStorage.setItem('pdf_sidebar_collapsed', isSidebarCollapsed)
  }, [isSidebarCollapsed])

  const messagesEndRef = useRef(null)

  // Stats and Chunks states
  const [indexStats, setIndexStats] = useState(null)
  const [isStatsModalOpen, setIsStatsModalOpen] = useState(false)
  const [isStatsLoading, setIsStatsLoading] = useState(false)

  const [chunks, setChunks] = useState([])
  const [isChunksDrawerOpen, setIsChunksDrawerOpen] = useState(false)
  const [isChunksLoading, setIsChunksLoading] = useState(false)

  // Semantic search states
  const [searchResults, setSearchResults] = useState(null)
  const [isSearching, setIsSearching] = useState(false)

  // Fetch user chats from MongoDB Atlas
  const fetchChats = async (userToken) => {
    try {
      const res = await fetch('http://localhost:8000/chats', {
        headers: { 'Authorization': `Bearer ${userToken}` }
      })
      if (res.ok) {
        const data = await res.json()
        if (data.length > 0) {
          setChats(data)
          // Always look for or create an empty chat session to start fresh
          const emptyChat = data.find(c => (!c.messages || c.messages.length === 0) && !c.uploadedFile)
          if (emptyChat) {
            setActiveChatId(emptyChat.id)
          } else {
            const newId = 'chat_' + Date.now()
            const newChat = {
              id: newId,
              name: 'New Chat',
              messages: [],
              uploadedFiles: [],
              uploadedFile: null,
              files: [],
              status: ''
            }
            setChats(prev => [newChat, ...prev])
            setActiveChatId(newId)

            await fetch('http://localhost:8000/chats', {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${userToken}`
              },
              body: JSON.stringify({ id: newId, name: 'New Chat' })
            })
          }
        } else {
          // Initialize with a default chat session in the DB
          const defaultId = 'chat_' + Date.now()
          const defaultChat = {
            id: defaultId,
            name: 'New Chat',
            messages: [],
            uploadedFiles: [],
            uploadedFile: null,
            files: [],
            status: ''
          }
          setChats([defaultChat])
          setActiveChatId(defaultId)

          await fetch('http://localhost:8000/chats', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'Authorization': `Bearer ${userToken}`
            },
            body: JSON.stringify({ id: defaultId, name: 'New Chat' })
          })
        }
      } else if (res.status === 401) {
        handleLogout()
      }
    } catch (err) {
      console.error('Failed to fetch chats from database', err)
    }
  }

  // Fetch chats on token validation
  useEffect(() => {
    if (token) {
      fetchChats(token)
    }
  }, [token])

  // Active chat ID is no longer persisted to localStorage to ensure fresh chat boxes on load

  // Sync active files from Pinecone namespaces on mount (restricted to user's files)
  useEffect(() => {
    if (!token) return

    const syncActiveFiles = async () => {
      try {
        const res = await fetch('http://localhost:8000/active-files', {
          headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) return
        const activeFiles = await res.json()

        setChats(prevChats => {
          if (!prevChats || prevChats.length === 0) return prevChats

          // Update chats with active file information
          return prevChats.map(c => {
            if (activeFiles[c.id]) {
              return {
                ...c,
                uploadedFiles: activeFiles[c.id],
                uploadedFile: activeFiles[c.id][0] || null,
                status: c.status || 'Uploaded'
              }
            } else {
              return {
                ...c,
                uploadedFiles: [],
                uploadedFile: null,
                status: c.status === 'Uploaded' ? '' : c.status
              }
            }
          })
        })
      } catch (err) {
        console.error('Failed to sync active files from database', err)
      }
    }
    syncActiveFiles()
  }, [token])

  // Scroll to bottom when message list changes
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chats, activeChatId])

  // Refetch chunks when changing active chat if drawer is open
  useEffect(() => {
    if (isChunksDrawerOpen && activeChatId) {
      fetchChatChunks(activeChatId)
    } else {
      setChunks([])
    }
  }, [activeChatId, isChunksDrawerOpen])

  // Auth Submit handler (Login / Register)
  const handleAuthSubmit = async (e) => {
    e.preventDefault()
    setAuthError('')
    setAuthLoading(true)

    const endpoint = authMode === 'login' ? '/auth/login' : '/auth/signup'
    const payload = authMode === 'login'
      ? { email: emailInput, password: passwordInput }
      : { email: emailInput, username: usernameInput, password: passwordInput }

    try {
      const res = await fetch(`http://localhost:8000${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.detail || 'Authentication failed.')
      }

      if (authMode === 'login') {
        localStorage.setItem('pdf_token', data.access_token)
        localStorage.setItem('pdf_user', JSON.stringify(data.user))
        setToken(data.access_token)
        setUser(data.user)

        // Reset forms
        setEmailInput('')
        setPasswordInput('')
      } else {
        // Switch to login tab on successful signup
        setAuthMode('login')
        setPasswordInput('')
        setUsernameInput('')
        setAuthError('Registration successful! Please log in.')
      }
    } catch (err) {
      setAuthError(err.message)
    } finally {
      setAuthLoading(false)
    }
  }

  // Forgot Password handler
  const handleForgotPasswordSubmit = async (e) => {
    e.preventDefault()
    setAuthError('')
    setAuthLoading(true)

    try {
      const res = await fetch('http://localhost:8000/auth/forgot-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: emailInput })
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.detail || 'Failed to send reset code.')
      }

      setAuthMode('reset')
      setAuthError('If the email exists, a 6-digit verification code has been printed to the backend console. Please enter it below.')
    } catch (err) {
      setAuthError(err.message)
    } finally {
      setAuthLoading(false)
    }
  }

  // Reset Password handler
  const handleResetPasswordSubmit = async (e) => {
    e.preventDefault()
    setAuthError('')
    setAuthLoading(true)

    try {
      const res = await fetch('http://localhost:8000/auth/reset-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: emailInput,
          code: codeInput,
          new_password: passwordInput
        })
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.detail || 'Password reset failed.')
      }

      setCodeInput('')
      setPasswordInput('')
      setAuthMode('login')
      setAuthError('Password reset successful! Please log in with your new password.')
    } catch (err) {
      setAuthError(err.message)
    } finally {
      setAuthLoading(false)
    }
  }

  // Logout handler
  const handleLogout = () => {
    localStorage.removeItem('pdf_token')
    localStorage.removeItem('pdf_user')
    localStorage.removeItem('pdf_active_chat_id')
    setToken(null)
    setUser(null)
    setChats([])
    setActiveChatId('')
  }

  const fetchIndexStats = async () => {
    setIsStatsLoading(true)
    try {
      const res = await fetch('http://localhost:8000/index-stats', {
        headers: { 'Authorization': `Bearer ${token}` }
      })
      const data = await res.json()
      setIndexStats(data)
    } catch (err) {
      console.error('Failed to fetch index stats', err)
    } finally {
      setIsStatsLoading(false)
    }
  }

  const fetchChatChunks = async (chatId) => {
    setIsChunksLoading(true)
    try {
      const res = await fetch(`http://localhost:8000/chat/${chatId}/chunks?limit=100`, {
        headers: { 'Authorization': `Bearer ${token}` }
      })
      const data = await res.json()
      setChunks(data)
    } catch (err) {
      console.error('Failed to fetch chat chunks', err)
    } finally {
      setIsChunksLoading(false)
    }
  }

  const runSemanticSearch = async (chatId, queryText) => {
    if (!queryText.trim()) return
    setIsSearching(true)
    const currentQuery = queryText
    setQuestion('') // Clear textarea input
    try {
      const res = await fetch(`http://localhost:8000/chat/${chatId}/search?query=${encodeURIComponent(currentQuery)}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      })
      const data = await res.json()
      setSearchResults(data)
    } catch (err) {
      console.error('Semantic search failed', err)
      setSearchResults({
        answer: 'Connection failed: backend unreachable.',
        matches: []
      })
    } finally {
      setIsSearching(false)
    }
  }

  const activeChat = chats.find(c => c.id === activeChatId) || chats[0]

  const setFilesForActiveChat = (selectedFiles) => {
    setChats(chats.map(c => {
      if (c.id === activeChatId) {
        return { ...c, files: selectedFiles }
      }
      return c
    }))
  }

  const setStatusForActiveChat = (statusMsg) => {
    setChats(chats.map(c => {
      if (c.id === activeChatId) {
        return { ...c, status: statusMsg }
      }
      return c
    }))
  }

  const uploadFiles = async (customFiles = null) => {
    const filesToUpload = customFiles || activeChat.files
    if (!filesToUpload || filesToUpload.length === 0) return
    setStatusForActiveChat('Uploading...')
    const form = new FormData()
    filesToUpload.forEach(file => {
      form.append('files', file)
    })

    try {
      const res = await fetch(`http://localhost:8000/upload-files?chat_id=${activeChatId}`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` },
        body: form,
      })
      const data = await res.json()
      if (res.ok && data.status === 'success') {
        setChats(chats.map(c => {
          if (c.id === activeChatId) {
            const newlyUploaded = data.uploaded || []
            const currentUploaded = c.uploadedFiles || []
            const updatedUploaded = Array.from(new Set([...currentUploaded, ...newlyUploaded]))
            const newMessages = [...(c.messages || []), ...(data.messages || [])]
            return {
              ...c,
              status: 'Uploaded',
              uploadedFiles: updatedUploaded,
              uploadedFile: updatedUploaded[0] || null,
              messages: newMessages,
              files: []
            }
          }
          return c
        }))
      } else {
        setStatusForActiveChat(data.detail || 'Upload failed')
      }
    } catch (err) {
      setStatusForActiveChat('Server unreachable')
    }
  }

  const deleteFile = async (filename) => {
    if (!filename) return
    setStatusForActiveChat('Deleting file...')
    try {
      const res = await fetch('http://localhost:8000/delete-file', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ chat_id: activeChatId, filename })
      })
      if (res.ok) {
        setChats(chats.map(c => {
          if (c.id === activeChatId) {
            const currentUploaded = c.uploadedFiles || []
            const updatedUploaded = currentUploaded.filter(f => f !== filename)
            const updatedMessages = (c.messages || []).filter(m => m.filename !== filename)
            return {
              ...c,
              status: updatedUploaded.length > 0 ? 'File deleted' : 'All files deleted',
              uploadedFiles: updatedUploaded,
              uploadedFile: updatedUploaded[0] || null,
              messages: updatedMessages,
              files: []
            }
          }
          return c
        }))
      } else {
        setStatusForActiveChat('Deletion failed')
      }
    } catch (err) {
      setStatusForActiveChat('Deletion failed')
    }
  }

  const askQuestion = async () => {
    if (!question.trim()) return
    const currentQuestion = question
    setQuestion('')

    // Check if files are uploaded for this chat
    const chatSession = chats.find(c => c.id === activeChatId)
    const hasFiles = chatSession && ((chatSession.uploadedFiles && chatSession.uploadedFiles.length > 0) || chatSession.uploadedFile)

    if (!hasFiles) {
      const updatedChats = chats.map(c => {
        if (c.id === activeChatId) {
          const newMessages = [
            ...c.messages,
            { role: 'user', content: currentQuestion },
            { role: 'assistant', content: 'Please upload a PDF, DOCX, TXT, or CSV document first using the + button in the query box or the upload box above.' }
          ]
          const newName = c.name === 'New Chat'
            ? (currentQuestion.slice(0, 24) + (currentQuestion.length > 24 ? '...' : ''))
            : c.name
          return { ...c, messages: newMessages, name: newName, status: 'Ready' }
        }
        return c
      })
      setChats(updatedChats)
      return
    }

    // Add user message to active chat immediately in local state
    const updatedChats = chats.map(c => {
      if (c.id === activeChatId) {
        const newMessages = [...c.messages, { role: 'user', content: currentQuestion }]
        const newName = c.name === 'New Chat'
          ? (currentQuestion.slice(0, 24) + (currentQuestion.length > 24 ? '...' : ''))
          : c.name
        return { ...c, messages: newMessages, name: newName }
      }
      return c
    })
    setChats(updatedChats)
    setStatusForActiveChat('Querying...')

    try {
      const res = await fetch('http://localhost:8000/query', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ question: currentQuestion, chat_id: activeChatId }),
      })
      const data = await res.json()

      // Update assistant response in local state
      const finalChats = updatedChats.map(c => {
        if (c.id === activeChatId) {
          const newName = c.name === 'New Chat'
            ? (currentQuestion.slice(0, 24) + (currentQuestion.length > 24 ? '...' : ''))
            : c.name
          return {
            ...c,
            name: newName,
            messages: [...c.messages, {
              role: 'assistant',
              content: data.answer || data.detail || 'No response.',
              matches: data.matches || []
            }],
            status: 'Ready'
          }
        }
        return c
      })
      setChats(finalChats)
    } catch (err) {
      const finalChats = updatedChats.map(c => {
        if (c.id === activeChatId) {
          return {
            ...c,
            messages: [...c.messages, { role: 'assistant', content: 'Connection failed: backend unreachable.' }],
            status: 'Error'
          }
        }
        return c
      })
      setChats(finalChats)
    }
  }

  const startNewChat = async () => {
    const newId = 'chat_' + Date.now()
    const newChat = {
      id: newId,
      name: 'New Chat',
      messages: [],
      uploadedFiles: [],
      uploadedFile: null,
      files: [],
      status: ''
    }

    // Save new chat session to MongoDB Atlas database
    try {
      const res = await fetch('http://localhost:8000/chats', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ id: newId, name: 'New Chat' })
      })
      if (!res.ok) throw new Error("Could not create chat session in DB")
    } catch (err) {
      console.error(err)
    }

    setChats([newChat, ...chats])
    setActiveChatId(newId)
    setIsSidebarOpen(false) // Close drawer on mobile
  }

  const deleteChat = async (id, e) => {
    e.stopPropagation()

    // Call backend to delete MongoDB document & Pinecone namespace
    try {
      await fetch('http://localhost:8000/delete-chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ chat_id: id })
      })
    } catch (err) {
      console.error('Failed to clear chat namespace on delete', err)
    }

    if (chats.length <= 1) {
      const resetId = 'chat_' + Date.now()
      const newChat = { id: resetId, name: 'New Chat', messages: [], uploadedFiles: [], uploadedFile: null, files: [], status: '' }

      try {
        await fetch('http://localhost:8000/chats', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`
          },
          body: JSON.stringify({ id: resetId, name: 'New Chat' })
        })
      } catch (err) {
        console.error("Failed to create default chat session", err)
      }

      setChats([newChat])
      setActiveChatId(resetId)
      return
    }

    const filtered = chats.filter(c => c.id !== id)
    setChats(filtered)
    if (activeChatId === id) {
      setActiveChatId(filtered[0].id)
    }
  }

  // Render Login overlay screen if not logged in
  if (!token) {
    return (
      <div className="auth-container">
        <div className="auth-card">
          <div className="auth-logo">
            <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
              <polyline points="14 2 14 8 20 8"></polyline>
              <line x1="16" y1="13" x2="8" y2="13"></line>
              <line x1="16" y1="17" x2="8" y2="17"></line>
              <polyline points="10 9 9 9 8 9"></polyline>
            </svg>
            <h2>PDF Chatbot</h2>
          </div>

          {(authMode === 'login' || authMode === 'signup') && (
            <div className="auth-tabs">
              <button
                className={`auth-tab ${authMode === 'login' ? 'active' : ''}`}
                onClick={() => { setAuthMode('login'); setAuthError(''); }}
              >
                Log In
              </button>
              <button
                className={`auth-tab ${authMode === 'signup' ? 'active' : ''}`}
                onClick={() => { setAuthMode('signup'); setAuthError(''); }}
              >
                Sign Up
              </button>
            </div>
          )}

          {authMode === 'forgot' && (
            <div className="auth-logo" style={{ marginTop: '10px' }}>
              <h3>Forgot Password</h3>
              <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', textAlign: 'center' }}>
                Enter your email address to receive a password reset code.
              </p>
            </div>
          )}

          {authMode === 'reset' && (
            <div className="auth-logo" style={{ marginTop: '10px' }}>
              <h3>Enter Verification Code</h3>
              <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', textAlign: 'center' }}>
                Enter the code sent to your console and your new password.
              </p>
            </div>
          )}

          <form
            onSubmit={
              authMode === 'forgot' ? handleForgotPasswordSubmit :
              authMode === 'reset' ? handleResetPasswordSubmit :
              handleAuthSubmit
            }
            className="auth-form"
          >
            {authError && (
              <div className={`auth-error-badge ${authError.includes('successful') || authError.includes('printed') || authError.includes('success') ? 'success' : ''}`}>
                {authError}
              </div>
            )}

            {(authMode === 'login' || authMode === 'signup') && (
              <>
                {authMode === 'signup' && (
                  <div className="form-group">
                    <label htmlFor="username">Username</label>
                    <input
                      id="username"
                      type="text"
                      value={usernameInput}
                      onChange={(e) => setUsernameInput(e.target.value)}
                      placeholder="Choose a username"
                      required
                    />
                  </div>
                )}

                <div className="form-group">
                  <label htmlFor="email">Email Address</label>
                  <input
                    id="email"
                    type="email"
                    value={emailInput}
                    onChange={(e) => setEmailInput(e.target.value)}
                    placeholder="email@example.com"
                    required
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="password">Password</label>
                  <input
                    id="password"
                    type="password"
                    value={passwordInput}
                    onChange={(e) => setPasswordInput(e.target.value)}
                    placeholder="••••••••"
                    required
                  />
                </div>

                {authMode === 'login' && (
                  <div className="auth-link-container">
                    <button
                      type="button"
                      className="auth-link"
                      onClick={() => { setAuthMode('forgot'); setAuthError(''); }}
                    >
                      Forgot password?
                    </button>
                  </div>
                )}
              </>
            )}

            {authMode === 'forgot' && (
              <div className="form-group">
                <label htmlFor="email">Email Address</label>
                <input
                  id="email"
                  type="email"
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  placeholder="email@example.com"
                  required
                />
              </div>
            )}

            {authMode === 'reset' && (
              <>
                <div className="form-group">
                  <label htmlFor="email">Email Address</label>
                  <input
                    id="email"
                    type="email"
                    value={emailInput}
                    onChange={(e) => setEmailInput(e.target.value)}
                    placeholder="email@example.com"
                    required
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="code">Verification Code</label>
                  <input
                    id="code"
                    type="text"
                    value={codeInput}
                    onChange={(e) => setCodeInput(e.target.value)}
                    placeholder="123456"
                    required
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="password">New Password</label>
                  <input
                    id="password"
                    type="password"
                    value={passwordInput}
                    onChange={(e) => setPasswordInput(e.target.value)}
                    placeholder="••••••••"
                    required
                  />
                </div>
              </>
            )}

            <button type="submit" className="auth-submit-btn" disabled={authLoading}>
              {authLoading ? (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <span className="spinner"></span>
                  Processing...
                </div>
              ) : (
                authMode === 'login' ? 'Log In' :
                authMode === 'signup' ? 'Sign Up' :
                authMode === 'forgot' ? 'Send Reset Code' :
                'Reset Password'
              )}
            </button>

            {authMode === 'forgot' && (
              <button
                type="button"
                className="auth-back-link"
                onClick={() => { setAuthMode('login'); setAuthError(''); }}
              >
                Back to Log In
              </button>
            )}

            {authMode === 'reset' && (
              <button
                type="button"
                className="auth-back-link"
                onClick={() => { setAuthMode('forgot'); setAuthError(''); }}
              >
                Back to Forgot Password
              </button>
            )}
          </form>
        </div>
      </div>
    )
  }

  // Fallback active chat object validation
  const currentActiveChat = activeChat || { messages: [], uploadedFile: null, file: null, status: '' }

  return (
    <div className="app-container">
      {/* Dimmed Background Overlay on mobile when sidebar is open */}
      {isSidebarOpen && (
        <div className="sidebar-overlay" onClick={() => setIsSidebarOpen(false)}></div>
      )}

      {/* Sidebar Navigation Drawer */}
      <aside className={`sidebar ${isSidebarOpen ? 'open' : ''} ${isSidebarCollapsed ? 'collapsed' : ''}`}>
        <div className="sidebar-header">
          <button className="new-chat-btn" onClick={startNewChat}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="12" y1="5" x2="12" y2="19"></line>
              <line x1="5" y1="12" x2="19" y2="12"></line>
            </svg>
            New Chat
          </button>
          <button className="collapse-sidebar-btn" onClick={() => setIsSidebarCollapsed(true)} title="Hide Sidebar">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <polyline points="15 18 9 12 15 6"></polyline>
            </svg>
          </button>
        </div>

        <div className="history-section">
          <h3>Chats</h3>
          <div className="chats-list">
            {chats.filter(c => (c.messages && c.messages.length > 0) || c.uploadedFile).map(c => (
              <div
                key={c.id}
                className={`chat-item ${c.id === activeChatId ? 'active' : ''}`}
                onClick={() => {
                  setActiveChatId(c.id)
                  setIsSidebarOpen(false) // Close drawer on mobile
                }}
              >
                <span className="chat-name">{c.name}</span>
                <button className="delete-chat-btn" onClick={(e) => deleteChat(c.id, e)}>
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <polyline points="3 6 5 6 21 6"></polyline>
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                  </svg>
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="sidebar-footer">
          {user && (
            <div className="user-profile-card">
              <div className="user-avatar">
                {user.username ? user.username[0].toUpperCase() : 'U'}
              </div>
              <div className="user-info">
                <span className="user-name" title={user.username}>{user.username}</span>
                <span className="user-email" title={user.email}>{user.email}</span>
              </div>
              <button className="logout-btn" onClick={handleLogout} title="Log Out">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path>
                  <polyline points="16 17 21 12 16 7"></polyline>
                  <line x1="21" y1="12" x2="9" y2="12"></line>
                </svg>
              </button>
            </div>
          )}
          <div className="app-meta">PDF Chatbot v1.0</div>
        </div>
      </aside>

      {/* Main Chat Area */}
      <main className="chat-area">
        <header className="chat-header">
          <div className="header-left">
            {isSidebarCollapsed ? (
              <button className="expand-sidebar-btn" onClick={() => setIsSidebarCollapsed(false)} title="Show Sidebar">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="9 18 15 12 9 6"></polyline>
                </svg>
              </button>
            ) : (
              <button className="menu-toggle-btn" onClick={() => setIsSidebarOpen(true)} title="Open Menu">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="3" y1="12" x2="21" y2="12"></line>
                  <line x1="3" y1="6" x2="21" y2="6"></line>
                  <line x1="3" y1="18" x2="21" y2="18"></line>
                </svg>
              </button>
            )}
            <h2>PDF Chatbot</h2>
          </div>
        </header>

        <div className="messages-container">
          <>

              {/* Render virtual/inline badges for any uploaded files not yet in the message feed */}
              {currentActiveChat.uploadedFiles && currentActiveChat.uploadedFiles
                .filter(filename => !currentActiveChat.messages.some(m => m.filename === filename))
                .map(filename => (
                  <div key={`virtual-${filename}`} className="message-wrapper user file-message">
                    <div className="inline-doc-badge">
                      <span className="doc-icon">📄</span>
                      <span className="doc-name" title={filename}>{filename}</span>
                      <button className="delete-inline-file-btn" onClick={() => deleteFile(filename)} title="Delete File">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                          <line x1="18" y1="6" x2="6" y2="18"></line>
                          <line x1="6" y1="6" x2="18" y2="18"></line>
                        </svg>
                      </button>
                    </div>
                  </div>
                ))}

              {currentActiveChat.messages.map((m, idx) => {
                if (m.is_file) {
                  return (
                    <div key={idx} className="message-wrapper user file-message">
                      <div className="inline-doc-badge">
                        <span className="doc-icon">📄</span>
                        <span className="doc-name" title={m.filename}>{m.filename}</span>
                        <button className="delete-inline-file-btn" onClick={() => deleteFile(m.filename)} title="Delete File">
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <line x1="18" y1="6" x2="6" y2="18"></line>
                            <line x1="6" y1="6" x2="18" y2="18"></line>
                          </svg>
                        </button>
                      </div>
                    </div>
                  );
                }
                if (m.role === 'assistant') {
                  return (
                    <div key={idx} className="message-wrapper assistant">
                      <div className="message-content">
                        <div className="message-text">
                          <MarkdownRenderer text={m.content} />
                        </div>
                      </div>
                    </div>
                  );
                }
                return (
                  <div key={idx} className="message-wrapper user">
                    <div className="message-content">
                      <div className="message-text">{m.content}</div>
                    </div>
                  </div>
                );
              })}
              {currentActiveChat.status === 'Querying...' && (
                <div className="message-wrapper assistant loading-message">
                  <div className="typing-indicator">
                    <span></span>
                    <span></span>
                    <span></span>
                    <span></span>
                    <span></span>
                  </div>
                </div>
              )}
            </>
          <div ref={messagesEndRef} />
        </div>

        {/* Input box is shown always for the active chat session */}
        {activeChatId && (
          <div className="input-area">
            <div className="input-wrapper">
              <label className="query-box-upload-btn" title="Upload documents">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="12" y1="5" x2="12" y2="19"></line>
                  <line x1="5" y1="12" x2="19" y2="12"></line>
                </svg>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.csv"
                  multiple
                  style={{ display: 'none' }}
                  onChange={(e) => uploadFiles(Array.from(e.target.files ?? []))}
                />
              </label>

              <textarea
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Message PDF Chatbot..."
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    askQuestion()
                  }
                }}
              />
              <button
                className="send-btn"
                onClick={askQuestion}
                disabled={!question.trim()}
                title="Send Message"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="22" y1="2" x2="11" y2="13"></line>
                  <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
                </svg>
              </button>
            </div>
            {currentActiveChat.status &&
             currentActiveChat.status !== 'Uploaded' &&
             currentActiveChat.status !== 'Querying...' &&
             currentActiveChat.status !== 'Ready' && (
              <div className="input-status">System: {currentActiveChat.status}</div>
            )}
          </div>
        )}
      </main>

      {/* Index Stats Modal */}
      {isStatsModalOpen && (
        <div className="modal-overlay" onClick={() => setIsStatsModalOpen(false)}>
          <div className="stats-modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>Pinecone Index Stats</h3>
              <button className="close-modal-btn" onClick={() => setIsStatsModalOpen(false)}>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <line x1="18" y1="6" x2="6" y2="18"></line>
                  <line x1="6" y1="6" x2="18" y2="18"></line>
                </svg>
              </button>
            </div>
            <div className="modal-content">
              {isStatsLoading ? (
                <div className="modal-loading">
                  <div className="loading-spinner"></div>
                  Fetching index statistics...
                </div>
              ) : !indexStats ? (
                <div className="modal-error">Failed to load index statistics.</div>
              ) : (
                <div className="stats-details">
                  <div className="stats-grid">
                    <div className="stats-card">
                      <span className="stats-label">Total Vectors</span>
                      <span className="stats-value">{indexStats.total_vector_count}</span>
                    </div>
                    <div className="stats-card">
                      <span className="stats-label">Dimension</span>
                      <span className="stats-value">{indexStats.dimension}</span>
                    </div>
                    <div className="stats-card">
                      <span className="stats-label">Metric</span>
                      <span className="stats-value">{indexStats.metric}</span>
                    </div>
                    <div className="stats-card">
                      <span className="stats-label">Index Fullness</span>
                      <span className="stats-value">{(indexStats.index_fullness * 100).toFixed(1)}%</span>
                    </div>
                  </div>

                  <h4>Active Namespaces</h4>
                  <div className="namespaces-table-wrapper">
                     <table className="namespaces-table">
                      <thead>
                        <tr>
                          <th>Namespace (Chat ID)</th>
                          <th style={{ textAlign: 'right' }}>Vectors</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(indexStats.namespaces || {}).map(([ns, data]) => (
                          <tr key={ns}>
                            <td className="ns-name">{ns}</td>
                            <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{data.vector_count}</td>
                          </tr>
                        ))}
                        {Object.keys(indexStats.namespaces || {}).length === 0 && (
                          <tr>
                            <td colSpan="2" className="no-data">No active namespaces found in index</td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Chunks Drawer */}
      <div className={`chunks-drawer ${isChunksDrawerOpen ? 'open' : ''}`}>
        <div className="drawer-header">
          <h3>Document Chunks</h3>
          <button className="close-drawer-btn" onClick={() => setIsChunksDrawerOpen(false)}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18"></line>
              <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
          </button>
        </div>
        <div className="drawer-content">
          {isChunksLoading ? (
            <div className="drawer-loading">
              <div className="loading-spinner"></div>
              Loading chunks from Pinecone...
            </div>
          ) : chunks.length === 0 ? (
            <div className="drawer-empty">No chunks found in this namespace.</div>
          ) : (
            <div className="chunks-list">
              <p className="chunks-summary">Found <strong>{chunks.length}</strong> vector chunks in namespace <code>{activeChatId}</code>.</p>
              {chunks.map((c, idx) => (
                <div key={c.id || idx} className="chunk-item">
                  <div className="chunk-item-meta">
                    <span className="chunk-badge">Chunk {idx + 1}</span>
                    <span className="chunk-id">ID: {c.id?.slice(0, 8)}...</span>
                  </div>
                  <div className="chunk-text">{c.text}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
      {isChunksDrawerOpen && (
        <div className="drawer-backdrop" onClick={() => setIsChunksDrawerOpen(false)}></div>
      )}
    </div>
  )
}

export default App
