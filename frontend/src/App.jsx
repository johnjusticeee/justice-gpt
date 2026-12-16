import { useState, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import {
  ArrowUp, Bot, ChevronDown, CircleHelp,
  FileSearch, Globe, LayoutDashboard, Menu, MessageSquare,
  Plus, Search, Settings, Shield, ShieldAlert, ShieldCheck,
  Sparkles, Terminal, Zap, Database, Lock,
  Clock, Server, PanelLeftClose, Trash2, Radar, Crosshair, Bug
} from 'lucide-react'
import './App.css'

const STORAGE_KEY = 'justice-gpt-conversations'
const OLD_STORAGE_KEY = 'justice-gpt-messages'
const API_BASE = import.meta.env.VITE_API_BASE || ''
const API_TOKEN_KEY = 'justice-gpt-api-token'

async function apiFetch(url, options = {}) {
  let token = localStorage.getItem(API_TOKEN_KEY)
  if (!token) {
    token = window.prompt('Enter the JUSTICE-GPT API access token') || ''
    if (token) localStorage.setItem(API_TOKEN_KEY, token)
  }
  const headers = new Headers(options.headers || {})
  if (token) headers.set('Authorization', `Bearer ${token}`)
  return fetch(url, { ...options, headers })
}

const formatApiDetail = detail => {
  if (typeof detail === 'string') return detail

  if (Array.isArray(detail)) {
    return detail.map(item => {
      if (typeof item === 'string') return item

      const location = Array.isArray(item?.loc)
        ? item.loc.filter(part => part !== 'body').join('.')
        : ''

      const message = item?.msg || 'Invalid request.'

      return location ? `${location}: ${message}` : message
    }).join(' · ')
  }

  if (detail && typeof detail === 'object') {
    return detail.message || detail.msg || detail.detail || 'Request failed.'
  }

  return 'Request failed.'
}

const createId = () =>
  globalThis.crypto?.randomUUID?.() ||
  `${Date.now()}-${Math.random().toString(36).slice(2)}`

const createConversation = (messages = []) => ({
  id: createId(),
  title: messages[0]?.content?.slice(0, 45) || 'New conversation',
  messages,
  createdAt: new Date().toISOString(),
  updatedAt: new Date().toISOString(),
})

const createInitialState = () => {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)

    if (saved) {
      const parsed = JSON.parse(saved)

      if (
        Array.isArray(parsed.conversations) &&
        parsed.conversations.length > 0
      ) {
        const activeExists = parsed.conversations.some(
          conversation =>
            conversation.id === parsed.activeConversationId
        )

        return {
          conversations: parsed.conversations,
          activeConversationId: activeExists
            ? parsed.activeConversationId
            : parsed.conversations[0].id,
        }
      }
    }

    // Migrate messages from the previous storage system.
    const oldMessages = JSON.parse(
      localStorage.getItem(OLD_STORAGE_KEY) || '[]'
    )

    const initialConversation = createConversation(
      Array.isArray(oldMessages) ? oldMessages : []
    )

    return {
      conversations: [initialConversation],
      activeConversationId: initialConversation.id,
    }
  } catch (error) {
    console.error('Failed to restore conversations:', error)

    const initialConversation = createConversation()

    return {
      conversations: [initialConversation],
      activeConversationId: initialConversation.id,
    }
  }
}

const navigation = [
  {
    title: 'WORKSPACE',
    items: [
      { id: 'overview', label: 'Overview', icon: LayoutDashboard },
      { id: 'assistant', label: 'AI Assistant', icon: MessageSquare },
      { id: 'terminal', label: 'Terminal', icon: Terminal },
    ],
  },
  {
    title: 'SECURITY OPERATIONS',
    items: [
      { id: 'recon', label: 'Reconnaissance', icon: Globe },
      { id: 'bug-bounty', label: 'Bug Bounty', icon: Bug },
      {
        id: 'vulnerabilities',
        label: 'Vulnerability Analysis',
        icon: ShieldAlert,
      },
      {
        id: 'knowledge',
        label: 'Knowledge Base',
        icon: Database,
      },
    ],
  },
]

const prompts = [
  {
    icon: ShieldCheck,
    title: 'Security assessment',
    text: 'Create an authorised web application security assessment plan.',
  },
  {
    icon: Globe,
    title: 'Reconnaissance',
    text: 'Explain passive reconnaissance and create a checklist for an authorised target.',
  },
  {
    icon: FileSearch,
    title: 'Analyse a vulnerability',
    text: 'Explain CVE severity, CVSS scoring and remediation priorities.',
  },
  {
    icon: ShieldAlert,
    title: 'Incident evidence',
    text: 'Create an evidence-preservation and incident-triage plan for an authorized investigation.',
  },
]

function App() {
  const [active, setActive] = useState('assistant')
  const [message, setMessage] = useState('')
  const [conversationData, setConversationData] = useState(createInitialState)
  const [loading, setLoading] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [error, setError] = useState('')
  const [chatAdminAuthorised, setChatAdminAuthorised] = useState(false)
  const [chatScopeConfirmed, setChatScopeConfirmed] = useState(false)
  const [reconTarget, setReconTarget] = useState('')
  const [reconAuthorised, setReconAuthorised] = useState(false)
  const [reconResult, setReconResult] = useState(null)
  const [reconLoading, setReconLoading] = useState(false)
  const [reconError, setReconError] = useState('')
  const [finding, setFinding] = useState('')
  const [findingAuthorised, setFindingAuthorised] = useState(false)
  const [analysisResult, setAnalysisResult] = useState(null)
  const [analysisLoading, setAnalysisLoading] = useState(false)
  const [analysisError, setAnalysisError] = useState('')
  const [knowledgeStatus, setKnowledgeStatus] = useState(null)
  const [knowledgeLoading, setKnowledgeLoading] = useState(false)
  const [knowledgeError, setKnowledgeError] = useState('')
  const [terminalCommand, setTerminalCommand] = useState('')
  const [terminalAuthorised, setTerminalAuthorised] = useState(false)
  const [adminAuthorizationAt, setAdminAuthorizationAt] = useState(null)
  const [terminalLoading, setTerminalLoading] = useState(false)
  const [systemStatus, setSystemStatus] = useState('checking')
  const [bountyProgram, setBountyProgram] = useState('')
  const [bountyScope, setBountyScope] = useState('')
  const [bountyExcluded, setBountyExcluded] = useState('')
  const [bountyRulesAccepted, setBountyRulesAccepted] = useState(false)
  const [bountyRunning, setBountyRunning] = useState(false)
  const [bountyError, setBountyError] = useState('')
  const [bountyResults, setBountyResults] = useState([])
  const [bountyScreenshotLoading, setBountyScreenshotLoading] = useState(false)
  const captureBountyScreenshot = async result => {
    if (!result?.target) return

    setBountyScreenshotLoading(true)

    try {
      const redirect = result.checks?.find(check => check.check === 'http_surface')?.redirect_url
      let screenshotUrl = redirect || `https://${result.target}/`

      const parsed = new URL(screenshotUrl)
      const targetHost = result.target.toLowerCase().replace(/^\./, '')

      if (parsed.protocol !== 'https:' || (parsed.hostname !== targetHost && !parsed.hostname.endsWith(`.${targetHost}`))) {
        throw new Error('Screenshot URL is outside the approved target scope.')
      }

      const response = await apiFetch(`${API_BASE}/api/v1/bug-bounty/screenshot`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target: result.target,
          url: parsed.toString(),
          authorised: true,
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Screenshot capture failed.')
      }

      setBountyResults(prev => prev.map(item =>
        item.target === result.target
          ? { ...item, screenshot: data }
          : item
      ))
    } catch (err) {
      setBountyError(err.message)
    } finally {
      setBountyScreenshotLoading(false)
    }
  }

  const buildBountyReport = () => ({
    program: bountyProgram,
    scope: bountyScope,
    exclusions: bountyExcluded,
    generatedAt: new Date().toISOString(),
    mode: 'passive_safe',
    results: bountyResults,
  })

  const downloadReport = (content, filename, mimeType) => {
    const blob = new Blob([content], { type: mimeType })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    URL.revokeObjectURL(url)
  }

  const buildMarkdownReport = report => {
    const lines = [
      `# ${report.program || 'Bug Bounty Report'}`,
      '',
      `Generated: ${report.generatedAt}`,
      `Mode: ${report.mode}`,
      '',
      '## Scope',
      report.scope || 'Not provided',
      '',
      '## Exclusions',
      report.exclusions || 'None',
      '',
      '## Assessment Evidence',
    ]

    for (const result of report.results) {
      lines.push('', `### ${result.target}`, `Status: ${result.status}`)

      if (result.detail) lines.push('', result.detail)

      if (Array.isArray(result.checks)) {
        for (const check of result.checks) {
          lines.push('', `#### ${check.check.replaceAll('_', ' ')}`, `Status: ${check.status}`)

          if (check.public_addresses?.length) lines.push(`Addresses: ${check.public_addresses.join(', ')}`)
          if (check.https_status != null) lines.push(`HTTPS status: ${check.https_status}`)
          if (check.redirect_url) lines.push(`Redirect: ${check.redirect_url}`)
          if (check.missing_security_headers?.length) lines.push(`Missing headers: ${check.missing_security_headers.join(', ')}`)
          if (check.status_code != null) lines.push(`Status code: ${check.status_code}`)
          if (check.timestamp) lines.push(`Timestamp: ${check.timestamp}`)
        }
      }
    }

    return lines.join('\n')
  }

  const buildPrintableReport = report => {
    const escaped = value => String(value ?? '')
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')

    const sections = report.results.map(result => {
      const evidence = Array.isArray(result.checks)
        ? result.checks.map(check => `
          <div class="evidence-row">
            <h3>${escaped(check.check.replaceAll('_', ' '))}</h3>
            <div><strong>Status</strong><span>${escaped(check.status)}</span></div>
            ${check.public_addresses?.length ? `<p><strong>Addresses:</strong> ${escaped(check.public_addresses.join(', '))}</p>` : ''}
            ${check.https_status != null ? `<p><strong>HTTPS status:</strong> ${check.https_status}</p>` : ''}
            ${check.redirect_url ? `<p><strong>Redirect:</strong> ${escaped(check.redirect_url)}</p>` : ''}
            ${check.missing_security_headers?.length ? `<p><strong>Missing headers:</strong> ${escaped(check.missing_security_headers.join(', '))}</p>` : ''}
            ${check.status_code != null ? `<p><strong>Status code:</strong> ${check.status_code}</p>` : ''}
            ${check.timestamp ? `<time>${escaped(check.timestamp)}</time>` : ''}
          </div>`).join('')
        : ''

      return `
        <section>
          <h2>${escaped(result.target)}</h2>
          <div><strong>Status:</strong> ${escaped(result.status)}</div>
          <p>${escaped(result.detail)}</p>
          ${evidence}
        </section>`
    }).join('')

    return `<!doctype html>
      <html><head><meta charset="utf-8"><title>Bug Bounty Report</title>
      <style>
        body{font-family:Arial,sans-serif;color:#172018;max-width:900px;margin:32px auto;padding:24px}h1{font-size:28px}h2{margin-top:28px;border-bottom:1px solid #ccd5cf;padding-bottom:8px}.meta{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:20px 0}.evidence-row{border:1px solid #ccd5cf;padding:14px;margin:10px 0}.evidence-row h3{text-transform:capitalize}.evidence-row div{display:flex;justify-content:space-between}time{display:block;color:#66776c}@media print{body{margin:0;padding:18px}}
      </style></head><body>
      <h1>${escaped(report.program)}</h1>
      <div class="meta"><div><strong>Generated</strong><br>${escaped(report.generatedAt)}</div><div><strong>Mode</strong><br>${escaped(report.mode)}</div></div>
      <h2>Scope</h2><p>${escaped(report.scope)}</p>
      <h2>Exclusions</h2><p>${escaped(report.exclusions || 'None')}</p>
      ${sections}
      </body></html>`
  }

  const [terminalHistory, setTerminalHistory] = useState([
    { type: 'system', output: 'JUSTICE-GPT PowerShell console ready.' },
  ])

  // Current conversation and its messages.
  const conversations = conversationData.conversations

  const activeConversation = conversations.find(
    conversation =>
      conversation.id === conversationData.activeConversationId
  )

  const messages = activeConversation?.messages || []

  useEffect(() => {
    try {
      localStorage.removeItem('justice-gpt-global-assets')
    } catch {
      // Browser storage may be unavailable; the inventory feature is removed regardless.
    }
  }, [])

  // Persist all conversations automatically.
  useEffect(() => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify(conversationData)
      )
    } catch (error) {
      console.error('Failed to save conversations:', error)
    }
  }, [conversationData])

  useEffect(() => {
    let active = true

    const checkStatus = async () => {
      try {
        const response = await fetch(`${API_BASE}/health`, { cache: 'no-store' })
        if (active) setSystemStatus(response.ok ? 'online' : 'degraded')
      } catch {
        if (active) setSystemStatus('offline')
      }
    }

    checkStatus()
    const interval = window.setInterval(checkStatus, 15000)

    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [])

  const loadKnowledgeStatus = async () => {
    setKnowledgeLoading(true)
    setKnowledgeError('')

    try {
      const response = await apiFetch(`${API_BASE}/api/v1/knowledge/status`)

      if (!response.ok) {
        throw new Error(`Knowledge status failed: HTTP ${response.status}`)
      }

      setKnowledgeStatus(await response.json())
    } catch (err) {
      setKnowledgeError(err.message)
    } finally {
      setKnowledgeLoading(false)
    }
  }

  const authorizeTerminal = () => {
    setTerminalAuthorised(true)
    setAdminAuthorizationAt(new Date())
    setTerminalHistory(prev => [
      ...prev,
      { type: 'system', output: 'Administrator authorization activated for this terminal session.' },
    ])
  }

  const revokeTerminalAuthorization = () => {
    setTerminalAuthorised(false)
    setAdminAuthorizationAt(null)
    setTerminalHistory(prev => [
      ...prev,
      { type: 'system', output: 'Administrator authorization revoked.' },
    ])
  }

  const runTerminalCommand = async (event) => {
    event.preventDefault()

    const command = terminalCommand.trim()

    if (!command || terminalLoading) return

    setTerminalLoading(true)
    setTerminalHistory(prev => [...prev, { type: 'command', output: command }])

    try {
      const response = await apiFetch(`${API_BASE}/api/v1/terminal/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          command,
          authorised: terminalAuthorised,
        }),
      })

      if (!response.ok) {
        const data = await response.json().catch(() => null)
        throw new Error(data?.detail || 'Terminal command failed.')
      }

      const reader = response.body?.getReader()

      if (!reader) {
        throw new Error('Streaming output is unavailable in this browser.')
      }

      const decoder = new TextDecoder()
      let terminalOutput = ''

      setTerminalHistory(prev => [...prev, { type: 'output', output: '' }])

      while (true) {
        const { done, value } = await reader.read()

        if (done) break

        const chunk = decoder.decode(value, { stream: true })
        const events = chunk.split('\n\n')

        for (const event of events) {
          if (!event.startsWith('data: ')) continue

          const text = event.slice(6)

          if (text.startsWith('[exit=')) continue

          terminalOutput += text

          setTerminalHistory(prev => {
            const next = [...prev]
            const lastIndex = next.length - 1

            if (next[lastIndex]?.type === 'output') {
              next[lastIndex] = { type: 'output', output: terminalOutput }
            }

            return next
          })
        }
      }
    } catch (err) {
      setTerminalHistory(prev => [
        ...prev,
        { type: 'error', output: err.message },
      ])
    } finally {
      setTerminalLoading(false)
      setTerminalCommand('')
    }
  }

  const runReconnaissance = async (event) => {
    event.preventDefault()
    setReconLoading(true)
    setReconError('')
    setReconResult(null)

    try {
      const response = await apiFetch(`${API_BASE}/api/v1/security/reconnaissance`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target: reconTarget,
          authorised: reconAuthorised,
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Reconnaissance request failed.')
      }

      setReconResult(data)
    } catch (err) {
      setReconError(err.message)
    } finally {
      setReconLoading(false)
    }
  }

  const analyseVulnerability = async (event) => {
    event.preventDefault()
    setAnalysisLoading(true)
    setAnalysisError('')
    setAnalysisResult(null)

    try {
      const response = await apiFetch(`${API_BASE}/api/v1/security/vulnerability-analysis`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          finding,
          authorised: findingAuthorised,
        }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Vulnerability analysis failed.')
      }

      setAnalysisResult(data)
    } catch (err) {
      setAnalysisError(err.message)
    } finally {
      setAnalysisLoading(false)
    }
  }

  // Safely update messages in the currently active conversation.
  const setMessages = (updater) => {
    setConversationData(prev => ({
      ...prev,
      conversations: prev.conversations.map(conversation => {
        if (conversation.id !== prev.activeConversationId) {
          return conversation
        }

        const updatedMessages =
          typeof updater === 'function'
            ? updater(conversation.messages)
            : updater

        const firstUserMessage = updatedMessages.find(
          item => item.role === 'user'
        )

        return {
          ...conversation,
          messages: updatedMessages,
          title:
            conversation.title === 'New conversation' &&
            firstUserMessage
              ? firstUserMessage.content.slice(0, 45)
              : conversation.title,
          updatedAt: new Date().toISOString(),
        }
      }),
    }))
  }

  // Create a new conversation.
  const createNewConversation = () => {
    const newConversation = createConversation()

    setConversationData(prev => ({
      conversations: [
        newConversation,
        ...prev.conversations,
      ],
      activeConversationId: newConversation.id,
    }))

    setActive('assistant')
    setError('')
    setMessage('')
  }

  // Switch between saved conversations.
  const switchConversation = (id) => {
    setConversationData(prev => {
      const exists = prev.conversations.some(
        conversation => conversation.id === id
      )

      if (!exists) return prev

      return {
        ...prev,
        activeConversationId: id,
      }
    })

    setActive('assistant')
    setError('')
    setMessage('')
  }

  // Delete a conversation.
  const deleteConversation = (id) => {
    setConversationData(prev => {
      const remaining = prev.conversations.filter(
        conversation => conversation.id !== id
      )

      // Always maintain one available conversation.
      if (remaining.length === 0) {
        const replacement = createConversation()

        return {
          conversations: [replacement],
          activeConversationId: replacement.id,
        }
      }

      return {
        conversations: remaining,
        activeConversationId:
          prev.activeConversationId === id
            ? remaining[0].id
            : prev.activeConversationId,
      }
    })

    setError('')
    setMessage('')
  }

  // Send a message to the FastAPI backend.
  const sendMessage = async (text = message) => {
    const clean = text.trim()

    if (!clean || loading) return

    // Ensure there is an active conversation.
    if (!activeConversation) {
      createNewConversation()
      return
    }

    setMessages(prev => [
      ...prev,
      { role: 'user', content: clean },
    ])

    setMessage('')
    setError('')
    setActive('assistant')
    setLoading(true)

    try {
      const response = await apiFetch(
        `${API_BASE}/api/v1/chat`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            message: clean,
            admin_authorised: chatAdminAuthorised,
            scope_confirmed: chatScopeConfirmed,
          }),
        }
      )

      if (!response.ok) {
        throw new Error(
          `API request failed: HTTP ${response.status}`
        )
      }

      const data = await response.json()
      let answer = data.response ?? data.message

      if (Array.isArray(data.actions) && data.actions.length > 0) {
        const actionSummary = data.actions.map(action => {
          if (action.type === 'confirmation_required') {
            return `**Authorization required** — ${action.message}`
          }

          if (action.type === 'reconnaissance') {
            return `**Reconnaissance complete** — \`${action.target}\` resolved to ${action.public_addresses?.join(', ') || 'no public addresses'}.`
          }

          if (action.type === 'bug_bounty_plan') {
            setActive('bug-bounty')
            setBountyScope(action.target)
            setBountyRulesAccepted(false)

            return `**Bug bounty plan created** — \`${action.target}\` is set for passive, written-scope assessment.`
          }

          if (action.type === 'terminal') {
            return `**Command executed** (exit ${action.exit_code ?? 'unknown'})\n\n\`\`\`text\n${action.output || ''}\n\`\`\``
          }

          if (action.type === 'terminal_error' || action.type === 'reconnaissance_error') {
            return `**Operation failed** — ${action.error || 'Unknown error'}`
          }

          if (action.type === 'missing_scope') {
            return `**Scope required** — ${action.message}`
          }

          return `**Action** — ${action.type}`
        }).join('\n\n')

        answer = `${answer}${answer ? '\n\n' : ''}---\n\n${actionSummary}`
      }

      if (!answer) {
        throw new Error('The API returned no response text.')
      }

      setMessages(prev => [
        ...prev,
        { role: 'assistant', content: answer },
      ])
    } catch (err) {
      setError(
        err.message === 'Failed to fetch'
          ? 'Cannot reach the backend. Check that FastAPI is running on port 8000 and that CORS is configured.'
          : err.message
      )
    } finally {
      setLoading(false)
    }
  }

  const activeLabel = navigation
    .flatMap(group => group.items)
    .find(item => item.id === active)?.label

  return (
    <div className="app-shell">

      {sidebarOpen && (
        <aside className="sidebar">

          <div className="brand">
            <div className="brand-mark" aria-label="JUSTICE-GPT">
              <span className="brand-monogram">JG</span>
              <Shield size={13} className="brand-shield" />
            </div>

            <div className="brand-name">
              <span className="brand-justice">JUSTICE</span>
              <span className="brand-gpt">GPT</span>
              <small><i />CYBER INTELLIGENCE</small>
            </div>

            <button
              className="icon-button sidebar-close"
              onClick={() => setSidebarOpen(false)}
              aria-label="Close sidebar"
            >
              <PanelLeftClose size={17} />
            </button>
          </div>

          <button
            className="new-chat"
            onClick={createNewConversation}
          >
            <Plus size={17} />
            New conversation
            <span>? K</span>
          </button>

          {/* Conversation history */}
          <div className="nav-group conversation-history">
            <div className="nav-heading">
              YOUR CONVERSATIONS
            </div>

            <div className="conversation-list">
              {conversations.map(conversation => (
                <div
                  key={conversation.id}
                  className={`conversation-item ${
                    conversation.id === conversationData.activeConversationId
                      ? 'active'
                      : ''
                  }`}
                >
                  <button
                    className="conversation-select"
                    onClick={() =>
                      switchConversation(conversation.id)
                    }
                    title={conversation.title}
                  >
                    <MessageSquare size={15} />
                    <span>
                      {conversation.title}
                    </span>
                  </button>

                  <button
                    className="conversation-delete"
                    onClick={() =>
                      deleteConversation(conversation.id)
                    }
                    aria-label="Delete conversation"
                    title="Delete conversation"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="nav-groups">
            {navigation.map(group => (
              <div className="nav-group" key={group.title}>
                <div className="nav-heading">
                  {group.title}
                </div>

                {group.items.map(item => {
                  const Icon = item.icon

                  return (
                    <button
                      key={item.id}
                      className={`nav-item ${
                        active === item.id ? 'active' : ''
                      }`}
                      onClick={() => {
                        setActive(item.id)
                        if (item.id === 'knowledge') loadKnowledgeStatus()
                      }}
                    >
                      <Icon size={17} />
                      <span>{item.label}</span>

                      {item.disabled && (
                        <span className="soon-tag">
                          DISABLED
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            ))}
          </div>

          <div className="sidebar-bottom">

            <div className="workspace-card">
              <div className="workspace-icon">
                <Zap size={17} />
              </div>

              <div>
                <strong>Personal workspace</strong>
                <small>Local development</small>
              </div>

              <ChevronDown size={15} />
            </div>

            <button
              className="nav-item"
              onClick={() => setActive('settings')}
            >
              <Settings size={17} />
              <span>Settings</span>
            </button>

            <button
              className="nav-item"
              onClick={() => setActive('help')}
            >
              <CircleHelp size={17} />
              <span>Help & documentation</span>
            </button>

            <div className="profile">
              <div className="avatar">JJ</div>

              <div>
                <strong>Administrator</strong>
                <small>System owner</small>
              </div>

              <div className="online-dot" />
            </div>

          </div>
        </aside>
      )}

      <main className="main-area">

        <header className="topbar">

          <div className="breadcrumbs">

            {!sidebarOpen && (
              <button
                className="icon-button"
                onClick={() => setSidebarOpen(true)}
              >
                <Menu size={18} />
              </button>
            )}

            <span className="topbar-brand"><b>JUSTICE</b><i>GPT</i></span>
            <span className="crumb-separator">/</span>

            <strong>
              {activeLabel ||
                (
                  active === 'settings'
                    ? 'Settings'
                    : active === 'help'
                      ? 'Help'
                      : 'Overview'
                )}
            </strong>
          </div>

          <div className="topbar-right">

            <div className={`connection ${systemStatus}`}>
              <span className="online-dot" />
              {systemStatus === 'online'
                ? 'API CONNECTED'
                : systemStatus === 'checking'
                  ? 'API CHECKING'
                  : 'API OFFLINE'}
            </div>

            <button className="icon-button">
              <Search size={17} />
            </button>

            <div className="top-avatar">JJ</div>

          </div>
        </header>

        <div className="content">

          {active === 'assistant' ? (

            <section className="assistant-view">

              <div className="assistant-heading">

                <div className="eyebrow">
                  <span className="pulse-dot" />
                  CYBER INTELLIGENCE ENGINE
                </div>

                <h1>
                  Your security.
                  <br />
                  <span>Under control.</span>
                </h1>

                <p>
                  An intelligent workspace for cybersecurity
                  research, analysis and authorised security operations.
                </p>

              </div>

              {messages.length === 0 ? (

                <div className="prompt-area">

                  <div className="prompt-label">
                    <Sparkles size={15} />
                    START WITH A TASK
                  </div>

                  <div className="prompt-grid">

                    {prompts.map(item => {
                      const Icon = item.icon

                      return (
                        <button
                          className="prompt-card"
                          key={item.title}
                          onClick={() => sendMessage(item.text)}
                        >
                          <div className="prompt-icon">
                            <Icon size={19} />
                          </div>

                          <strong>{item.title}</strong>

                          <span>{item.text}</span>

                          <ArrowUp
                            size={15}
                            className="prompt-arrow"
                          />
                        </button>
                      )
                    })}

                  </div>
                </div>

              ) : (

                <div className="chat-history">

                  {messages.map((item, i) => (

                    <div
                      className={`chat-message ${item.role}`}
                      key={`${activeConversation?.id}-${i}`}
                    >

                      <div className="message-avatar">
                        {item.role === 'assistant'
                          ? <Shield size={17} />
                          : 'JJ'}
                      </div>

                      <div className="message-body">

                        <strong>
                          {item.role === 'assistant'
                            ? 'JUSTICE-GPT'
                            : 'You'}
                        </strong>

                        <div className="message-content">

                          {item.role === 'assistant' ? (

                            <ReactMarkdown
                              remarkPlugins={[remarkGfm]}
                              components={{
                                code({
                                  inline,
                                  className,
                                  children,
                                  ...props
                                }) {
                                  const match =
                                    /language-(\w+)/.exec(
                                      className || ''
                                    )

                                  const language = match
                                    ? match[1]
                                    : 'text'

                                  return !inline && match ? (

                                    <SyntaxHighlighter
                                      style={oneDark}
                                      language={language}
                                      PreTag="div"
                                      showLineNumbers
                                      wrapLongLines
                                      {...props}
                                    >
                                      {String(children).replace(
                                        /\n$/,
                                        ''
                                      )}
                                    </SyntaxHighlighter>

                                  ) : (

                                    <code
                                      className={className}
                                      {...props}
                                    >
                                      {children}
                                    </code>

                                  )
                                },
                              }}
                            >
                              {item.content}
                            </ReactMarkdown>

                          ) : (

                            item.content

                          )}

                        </div>
                      </div>
                    </div>

                  ))}

                  {loading && (
                    <div className="chat-message assistant">

                      <div className="message-avatar">
                        <Shield size={17} />
                      </div>

                      <div className="message-body">

                        <strong>JUSTICE-GPT</strong>

                        <div className="typing">
                          <i />
                          <i />
                          <i />
                          Analysing your request...
                        </div>

                      </div>
                    </div>
                  )}

                </div>

              )}

              {error && (
                <div className="error-banner">
                  <ShieldAlert size={17} />
                  {error}
                </div>
              )}

              <div className="composer-wrap">

                <div className="chat-action-authorization">
                  <label>
                    <input
                      type="checkbox"
                      checked={chatAdminAuthorised}
                      onChange={event => setChatAdminAuthorised(event.target.checked)}
                    />
                    Admin authorized
                  </label>

                  <label>
                    <input
                      type="checkbox"
                      checked={chatScopeConfirmed}
                      onChange={event => setChatScopeConfirmed(event.target.checked)}
                    />
                    Scope confirmed
                  </label>

                  <span>
                    Required for chat-triggered operations
                  </span>
                </div>

                <form
                  className="composer"
                  onSubmit={e => {
                    e.preventDefault()
                    sendMessage()
                  }}
                >

                  <textarea
                    value={message}
                    onChange={e => setMessage(e.target.value)}
                    onKeyDown={e => {
                      if (
                        e.key === 'Enter' &&
                        !e.shiftKey
                      ) {
                        e.preventDefault()
                        sendMessage()
                      }
                    }}
                    placeholder="Ask JUSTICE-GPT anything about cybersecurity..."
                    rows={2}
                  />

                  <div className="composer-footer">

                    <div className="composer-hint">
                      <Lock size={13} />
                      Use only on systems you are authorised to test
                    </div>

                    <button
                      className="send-button"
                      type="submit"
                      disabled={!message.trim() || loading}
                    >
                      {loading
                        ? <span className="spinner" />
                        : <ArrowUp size={19} />}
                    </button>

                  </div>
                </form>

                <div className="disclaimer">
                  AI-generated responses may contain inaccuracies.
                  Verify findings before taking action.
                </div>

              </div>

            </section>

          ) : active === 'overview' ? (

            <section className="overview-view">

              <div className="eyebrow">
                <span className="pulse-dot" />
                SYSTEM OVERVIEW
              </div>

              <h1>
                Command centre<span>.</span>
              </h1>

              <p className="view-subtitle">
                Your cybersecurity workspace at a glance.
              </p>

              <div className="metrics-grid">

                <div className="metric-card">
                  <div className="metric-top">
                    <span>API STATUS</span>
                    <Server size={18} />
                  </div>

                  <strong className="metric-value healthy">
                    Operational
                  </strong>

                  <small>
                    <span className="online-dot" />
                    Backend responding
                  </small>
                </div>

                <div className="metric-card">
                  <div className="metric-top">
                    <span>AI ENGINE</span>
                    <Bot size={18} />
                  </div>

                  <strong className="metric-value">
                    Connected
                  </strong>

                  <small>
                    Remote inference configured
                  </small>
                </div>

                <div className="metric-card">
                  <div className="metric-top">
                    <span>SECURITY MODULES</span>
                    <ShieldCheck size={18} />
                  </div>

                  <strong className="metric-value healthy">
                    3 modules live
                  </strong>

                  <small>
                    Recon, analysis and knowledge
                  </small>
                </div>

              </div>

              <div className="section-title">
                WORKSPACE MODULES
              </div>

              <div className="module-grid">

                {navigation.flatMap(group => group.items).map(item => {
                  const Icon = item.icon

                  return (
                    <button
                      className="module-card"
                      key={item.id}
                      onClick={() => {
                        setActive(item.id)
                        if (item.id === 'knowledge') loadKnowledgeStatus()
                      }}
                    >
                      <Icon size={21} />

                      <strong>{item.label}</strong>

                      <span>
                        {item.disabled
                          ? 'Arbitrary shell access disabled'
                          : 'Open workspace'}
                      </span>

                      <ChevronDown size={15} />
                    </button>
                  )
                })}

              </div>

              <button
                className="primary-button"
                onClick={() => setActive('assistant')}
              >
                <MessageSquare size={16} />
                Open AI assistant
              </button>

            </section>

          ) : active === 'bug-bounty' ? (

            <section className="module-view bug-bounty-view">
              <div className="eyebrow"><span className="pulse-dot" />AUTHORIZED BUG BOUNTY OPERATIONS</div>
              <h1>Bug bounty<span>.</span></h1>
              <p className="view-subtitle">Run passive, scoped discovery and evidence collection only. The workspace blocks targets outside written program scope.</p>

              <div className="bounty-layout">
                <form
                  className="module-panel bounty-config"
                  onSubmit={async event => {
                    event.preventDefault()
                    setBountyError('')
                    setBountyResults([])

                    const targets = bountyScope
                      .split(/[,\n]/)
                      .map(target => target.trim())
                      .filter(Boolean)

                    if (!bountyProgram.trim() || targets.length === 0) {
                      setBountyError('Program name and at least one in-scope target are required.')
                      return
                    }

                    if (!bountyRulesAccepted) {
                      setBountyError('Confirm the program rules and written scope before starting.')
                      return
                    }

                    const excluded = bountyExcluded
                      .split(/[,\n]/)
                      .map(target => target.trim().toLowerCase())
                      .filter(Boolean)

                    setBountyRunning(true)

                    const results = []

                    for (const target of targets) {
                      const normalized = target.toLowerCase()
                      try {
                        const response = await apiFetch(`${API_BASE}/api/v1/bug-bounty/run`, {
                          method: 'POST',
                          headers: { 'Content-Type': 'application/json' },
                          body: JSON.stringify({
                            program: bountyProgram,
                            target,
                            scope: targets,
                            exclusions: excluded,
                            authorised: true,
                          }),
                        })

                        const data = await response.json()

                        if (excluded.includes(normalized)) {
                          results.push({ target, status: 'excluded', detail: 'Target is listed outside scope.' })
                        } else if (!response.ok) {
                          results.push({ target, status: 'blocked', detail: data.detail || 'Request rejected.' })
                        } else {
                          const reachable = data.checks.find(check => check.check === 'http_surface')
                          const dns = data.checks.find(check => check.check === 'dns_resolution')

                          results.push({
                            target,
                            status: 'assessed',
                            detail: reachable?.status === 'reachable'
                              ? `HTTP surface reachable. HTTPS: ${reachable.https_status ?? 'n/a'}, missing headers: ${reachable.missing_security_headers?.join(', ') || 'none'}.`
                              : 'HTTP surface not reachable.',
                            addresses: dns?.public_addresses || [],
                            checks: data.checks,
                            generatedAt: data.generated_at,
                          })
                        }
                      } catch (err) {
                        results.push({ target, status: 'error', detail: err.message })
                      }
                    }

                    setBountyResults(results)
                    setBountyRunning(false)
                  }}
                >
                  <label>
                    Program name
                    <input
                      value={bountyProgram}
                      onChange={event => setBountyProgram(event.target.value)}
                      placeholder="Example Bug Bounty Program"
                    />
                  </label>

                  <label>
                    In-scope domains or hosts
                    <textarea
                      value={bountyScope}
                      onChange={event => setBountyScope(event.target.value)}
                      placeholder="example.com\napi.example.com"
                      rows={5}
                    />
                  </label>

                  <label>
                    Explicit exclusions
                    <textarea
                      value={bountyExcluded}
                      onChange={event => setBountyExcluded(event.target.value)}
                      placeholder="third-party.example\nlegacy.example.com"
                      rows={3}
                    />
                  </label>

                  <label className="authorization-check">
                    <input
                      type="checkbox"
                      checked={bountyRulesAccepted}
                      onChange={event => setBountyRulesAccepted(event.target.checked)}
                    />
                    I have written authorization and reviewed this program's rules of engagement.
                  </label>

                  <button className="primary-button" type="submit" disabled={bountyRunning || !bountyRulesAccepted}>
                    <Radar size={16} />
                    {bountyRunning ? 'Running passive checks...' : 'Start scoped assessment'}
                  </button>
                </form>

                <aside className="bounty-panel">
                  <div className="asset-panel-heading">
                    <div>
                      <span>ASSESSMENT STATUS</span>
                      <strong>{bountyRunning ? 'RUNNING' : 'READY'}</strong>
                    </div>
                    <Bug size={17} />
                  </div>

                  {bountyError && <div className="error-banner"><ShieldAlert size={17} />{bountyError}</div>}

                  <div className="bounty-results">
                    {bountyResults.length === 0 ? (
                      <div className="bounty-empty">
                        <Crosshair size={22} />
                        <strong>No assessment run yet</strong>
                        <span>Results will appear after passive scoped checks complete.</span>
                      </div>
                    ) : bountyResults.map((result, index) => (
                      <div className={`bounty-result ${result.status}`} key={`${result.target}-${index}`}>
                        <div>
                          <strong>{result.target}</strong>
                          <span>{result.status}</span>
                        </div>
                        <p>{result.detail}</p>

                        {Array.isArray(result.checks) && (
                          <div className="bounty-evidence">
                            {result.checks.map((check, checkIndex) => (
                              <div className="evidence-row" key={`${check.check}-${checkIndex}`}>
                                <div>
                                  <strong>{check.check.replaceAll('_', ' ')}</strong>
                                  <span>{check.status}</span>
                                </div>

                                {check.public_addresses?.length > 0 && (
                                  <p><b>Addresses:</b> {check.public_addresses.join(', ')}</p>
                                )}

                                {check.https_status != null && (
                                  <p><b>HTTPS status:</b> {check.https_status}</p>
                                )}

                                {check.redirect_url && (
                                  <p><b>Redirect:</b> {check.redirect_url}</p>
                                )}

                                {check.missing_security_headers?.length > 0 && (
                                  <p><b>Missing headers:</b> {check.missing_security_headers.join(', ')}</p>
                                )}

                                {check.status_code != null && (
                                  <p><b>Status code:</b> {check.status_code}</p>
                                )}

                                {check.timestamp && (
                                  <time>{check.timestamp}</time>
                                )}
                              </div>
                            ))}
                          </div>
                        )}

                        <button
                          type="button"
                          className="secondary-button bounty-screenshot-button"
                          onClick={() => captureBountyScreenshot(result)}
                          disabled={bountyScreenshotLoading}
                        >
                          <FileSearch size={15} />
                          {bountyScreenshotLoading ? 'Capturing...' : 'Capture screenshot'}
                        </button>

                        {result.screenshot?.status === 'captured' && (
                          <div className="bounty-screenshot-preview">
                            <img
                              src={`${API_BASE}/screenshots/${encodeURIComponent(result.screenshot.filename)}`}
                              alt={`Screenshot evidence for ${result.target}`}
                            />
                            <a
                              href={`${API_BASE}/screenshots/${encodeURIComponent(result.screenshot.filename)}`}
                              target="_blank"
                              rel="noreferrer"
                            >
                              Open screenshot evidence
                            </a>
                          </div>
                        )}

                        {result.generatedAt && (
                          <div className="bounty-finding-summary">
                            <span>SECURITY ANALYSIS</span>
                            <strong>
                              {result.checks?.find(check => check.check === 'http_surface')?.missing_security_headers?.length
                                ? 'Security headers require review'
                                : 'No immediate header findings'}
                            </strong>
                            <small>Observed {new Date(result.generatedAt).toLocaleString()}</small>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>

                  {bountyResults.length > 0 && (
                    <div className="bounty-export-actions">
                    <button
                      type="button"
                      className="secondary-button"
                      onClick={async () => {
                        const report = JSON.stringify({
                          program: bountyProgram,
                          scope: bountyScope,
                          exclusions: bountyExcluded,
                          generatedAt: new Date().toISOString(),
                          results: bountyResults,
                        }, null, 2)

                        try {
                          await navigator.clipboard.writeText(report)
                          setBountyError('Evidence copied to clipboard.')
                        } catch {
                          setBountyError('Clipboard access is unavailable.')
                        }
                      }}
                    >
                      <FileSearch size={16} />Copy evidence
                    </button>
                    <button
                      type="button"
                      className="primary-button"
                      onClick={() => {
                        const report = JSON.stringify({
                          program: bountyProgram,
                          scope: bountyScope,
                          exclusions: bountyExcluded,
                          generatedAt: new Date().toISOString(),
                          results: bountyResults,
                        }, null, 2)
                        const blob = new Blob([report], { type: 'application/json' })
                        const url = URL.createObjectURL(blob)
                        const link = document.createElement('a')
                        link.href = url
                        link.download = 'bug-bounty-evidence.json'
                        link.click()
                        URL.revokeObjectURL(url)
                      }}
                    >
                      <Clock size={16} />JSON report
                    </button>
                    <button
                      type="button"
                      className="secondary-button"
                      onClick={() => downloadReport(buildMarkdownReport(buildBountyReport()), 'bug-bounty-evidence.md', 'text/markdown;charset=utf-8')}
                    >
                      <FileSearch size={16} />Markdown report
                    </button>
                    <button
                      type="button"
                      className="secondary-button"
                      onClick={() => {
                        const html = buildPrintableReport(buildBountyReport())
                        const blob = new Blob([html], { type: 'text/html;charset=utf-8' })
                        const url = URL.createObjectURL(blob)
                        const win = window.open(url, '_blank')

                        if (win) {
                          win.addEventListener('load', () => win.print())
                        }

                        setTimeout(() => URL.revokeObjectURL(url), 30000)
                      }}
                    >
                      <Clock size={16} />Print / PDF
                    </button>
                    </div>
                  )}
                </aside>
              </div>

              <div className="bounty-boundary">
                <Lock size={16} />
                <span>PASSIVE MODE ONLY</span>
                <strong>No exploitation, brute force, credential attacks or out-of-scope scanning.</strong>
              </div>
            </section>

          ) : active === 'recon' ? (

            <section className="module-view">
              <div className="eyebrow"><span className="pulse-dot" />AUTHORIZED RECONNAISSANCE</div>
              <h1>Passive reconnaissance<span>.</span></h1>
              <p className="view-subtitle">Resolve and identify public targets only. This module does not scan ports or execute exploits.</p>

              <form className="module-panel" onSubmit={runReconnaissance}>
                <label>
                  Target hostname or public IP
                  <input
                    value={reconTarget}
                    onChange={event => setReconTarget(event.target.value)}
                    placeholder="example.com or 203.0.113.10"
                    disabled={reconLoading}
                  />
                </label>

                <label className="authorization-check">
                  <input
                    type="checkbox"
                    checked={reconAuthorised}
                    onChange={event => setReconAuthorised(event.target.checked)}
                  />
                  I have written authorization to assess this target.
                </label>

                <button className="primary-button" type="submit" disabled={reconLoading || !reconTarget.trim()}>
                  <Globe size={16} />
                  {reconLoading ? 'Resolving...' : 'Resolve target'}
                </button>
              </form>

              {reconError && <div className="error-banner"><ShieldAlert size={17} />{reconError}</div>}

              {reconResult && (
                <div className="result-panel">
                  <div className="result-header"><strong>{reconResult.target}</strong><span>PASSIVE DNS</span></div>
                  <div className="result-grid">
                    <div><span>RESOLVED ADDRESSES</span><strong>{reconResult.resolved_addresses.join(', ')}</strong></div>
                    <div><span>PUBLIC ADDRESSES</span><strong>{reconResult.public_addresses.join(', ')}</strong></div>
                  </div>
                  {reconResult.warnings.map(warning => (
                    <p className="result-warning" key={warning}><Lock size={14} />{warning}</p>
                  ))}
                </div>
              )}
            </section>

          ) : active === 'vulnerabilities' ? (

            <section className="module-view">
              <div className="eyebrow"><span className="pulse-dot" />DEFENSIVE ANALYSIS</div>
              <h1>Vulnerability analysis<span>.</span></h1>
              <p className="view-subtitle">Turn evidence into remediation priorities without generating exploit instructions.</p>

              <form className="module-panel" onSubmit={analyseVulnerability}>
                <label>
                  Finding or CVE details
                  <textarea
                    value={finding}
                    onChange={event => setFinding(event.target.value)}
                    placeholder="Paste a finding, observed behavior, CVE context or assessment evidence..."
                    rows={5}
                    disabled={analysisLoading}
                  />
                </label>

                <label className="authorization-check">
                  <input
                    type="checkbox"
                    checked={findingAuthorised}
                    onChange={event => setFindingAuthorised(event.target.checked)}
                  />
                  This finding belongs to an authorized assessment.
                </label>

                <button className="primary-button" type="submit" disabled={analysisLoading || !finding.trim()}>
                  <ShieldAlert size={16} />
                  {analysisLoading ? 'Analysing...' : 'Analyse finding'}
                </button>
              </form>

              {analysisError && <div className="error-banner"><ShieldAlert size={17} />{analysisError}</div>}

              {analysisResult && (
                <div className="analysis-panel">
                  <div className="result-header"><strong>Assessment output</strong><span>{analysisResult.rag_chunks} RAG CHUNKS</span></div>
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{analysisResult.analysis}</ReactMarkdown>
                </div>
              )}
            </section>

          ) : active === 'knowledge' ? (

            <section className="module-view">
              <div className="eyebrow"><span className="pulse-dot" />RETRIEVAL SYSTEM</div>
              <h1>Knowledge base<span>.</span></h1>
              <p className="view-subtitle">Read-only status for the existing persistent Chroma index.</p>

              <div className="knowledge-actions">
                <button className="primary-button" onClick={loadKnowledgeStatus} disabled={knowledgeLoading}>
                  <Database size={16} />{knowledgeLoading ? 'Refreshing...' : 'Refresh status'}
                </button>
              </div>

              {knowledgeError && <div className="error-banner"><ShieldAlert size={17} />{knowledgeError}</div>}

              {knowledgeStatus && (
                <div className="metrics-grid">
                  <div className="metric-card">
                    <div className="metric-top"><span>COLLECTION</span><Database size={18} /></div>
                    <strong className="metric-value">{knowledgeStatus.collection}</strong>
                    <small>{knowledgeStatus.available ? 'Index available' : 'Index empty'}</small>
                  </div>
                  <div className="metric-card">
                    <div className="metric-top"><span>CHUNK COUNT</span><FileSearch size={18} /></div>
                    <strong className="metric-value">{knowledgeStatus.chunks}</strong>
                    <small>Indexed knowledge chunks</small>
                  </div>
                  <div className="metric-card">
                    <div className="metric-top"><span>DOCUMENT SOURCES</span><ShieldCheck size={18} /></div>
                    <strong className="metric-value">{knowledgeStatus.sources.length}</strong>
                    <small>{knowledgeStatus.sources.length ? knowledgeStatus.sources.join(', ') : 'No sources indexed'}</small>
                  </div>
                </div>
              )}
            </section>

          ) : active === 'settings' ? (

            <section className="module-view">
              <div className="eyebrow"><span className="pulse-dot" />CONFIGURATION</div>
              <h1>Settings<span>.</span></h1>
              <p className="view-subtitle">Local runtime configuration is loaded from the backend environment.</p>
              <div className="module-panel settings-panel">
                <div><span>Backend</span><strong>127.0.0.1:8001</strong></div>
                <div><span>Chat storage</span><strong>Browser localStorage</strong></div>
                <div><span>Knowledge index</span><strong>Persistent ChromaDB</strong></div>
                <div><span>Security mode</span><strong>Authorization-required</strong></div>

              </div>
            </section>

          ) : active === 'help' ? (

            <section className="module-view">
              <div className="eyebrow"><span className="pulse-dot" />OPERATOR GUIDE</div>
              <h1>Help<span>.</span></h1>
              <p className="view-subtitle">JUSTICE-GPT supports defensive cybersecurity research and authorized assessment workflows.</p>
              <div className="module-panel help-panel">
                <p><strong>AI Assistant:</strong> Ask cybersecurity questions with automatic RAG routing.</p>
                <p><strong>Reconnaissance:</strong> Passive DNS resolution only, for publicly addressable authorized targets.</p>
                <p><strong>Vulnerability Analysis:</strong> Evidence-based defensive triage and remediation planning.</p>
                <p><strong>Knowledge Base:</strong> Inspect the existing persistent RAG collection without changing its data.</p>
              </div>
            </section>

          ) : active === 'terminal' ? (

            <section className="module-view terminal-view">
              <div className="eyebrow"><span className="pulse-dot" />LOCAL POWERSHELL CONSOLE</div>
              <h1>Terminal<span>.</span></h1>
              <p className="view-subtitle">Run local PowerShell commands, pipes, scripts and system operations. Commands execute only after administrator authorization is active.</p>

              <div className={`admin-authorization ${terminalAuthorised ? 'active' : ''}`}>
                <div>
                  <span>ADMINISTRATOR AUTHORIZATION</span>
                  <strong>{terminalAuthorised ? 'ACTIVE SESSION' : 'NOT AUTHORIZED'}</strong>
                  {terminalAuthorised && adminAuthorizationAt && (
                    <small>Activated {adminAuthorizationAt.toLocaleTimeString()}</small>
                  )}
                </div>

                <button
                  type="button"
                  className={terminalAuthorised ? 'revoke-button' : 'primary-button'}
                  onClick={terminalAuthorised
                    ? revokeTerminalAuthorization
                    : authorizeTerminal}
                >
                  <ShieldCheck size={16} />
                  {terminalAuthorised ? 'Revoke authorization' : 'Authorize as administrator'}
                </button>
              </div>

              <div className="terminal-window">
                <div className="terminal-bar">
                  <span><i /><i /><i /></span>
                  <strong>justice-gpt@cyber</strong>
                  <button
                    type="button"
                    className="terminal-clear"
                    onClick={() => setTerminalHistory([
                      { type: 'system', output: 'Terminal cleared.' },
                    ])}
                  >
                    Clear
                  </button>
                </div>

                <div className="terminal-output">
                  {terminalHistory.map((item, index) => (
                    <div className={`terminal-line ${item.type}`} key={`${item.type}-${index}`}>
                      {item.type === 'command' && <span className="terminal-prompt">$ </span>}
                      {item.type === 'error' && <span className="terminal-prompt">ERR </span>}
                      {item.output}
                    </div>
                  ))}
                </div>

                <form className="terminal-form" onSubmit={runTerminalCommand}>
                  <label className="terminal-command">
                    <span>$</span>
                    <input
                      value={terminalCommand}
                      onChange={event => setTerminalCommand(event.target.value)}
                      placeholder="Enter a PowerShell command"
                      disabled={terminalLoading}
                      autoComplete="off"
                    />
                  </label>

                  <span className={`terminal-auth-state ${terminalAuthorised ? 'active' : ''}`}>
                    {terminalAuthorised ? 'AUTHORIZED' : 'AUTHORIZATION REQUIRED'}
                  </span>

                  <button className="primary-button" type="submit" disabled={terminalLoading || !terminalCommand.trim() || !terminalAuthorised}>
                    <Terminal size={16} />
                    {terminalLoading ? 'Running...' : 'Execute'}
                  </button>
                </form>
              </div>
            </section>

          ) : (

            <section className="placeholder-view">
              <div className="placeholder-icon"><CircleHelp /></div>
              <div className="eyebrow">JUSTICE-GPT / WORKSPACE</div>
              <h1>Workspace</h1>
              <p>Select an available module from the sidebar.</p>
            </section>

          )}

        </div>

        <footer className="statusbar">

          <div>
            <span className="online-dot" />
            SYSTEM ONLINE
            <span className="status-divider">|</span>
            DEVELOPMENT ENVIRONMENT
          </div>

          <div>
            JUSTICE-GPT CYBER
            <span className="status-divider">|</span>
            v0.3.0
            <span className="status-divider">|</span>
            <Clock size={12} />
            LOCAL INSTANCE
          </div>

        </footer>

      </main>
    </div>
  )
}

export default App
