import { useState, useRef, useEffect, useCallback } from 'react'
import { Send, Plus, Code, MessageSquare, Trash2, ChevronLeft, ChevronRight } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { chatApi } from '../services/api'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
}

interface Citation {
  chunk_id: string
  file_path: string
  repository: string
  start_line: number
  end_line: number
}

interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
  message_count: number
}

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [loadingConversations, setLoadingConversations] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  // Load conversations on mount
  useEffect(() => {
    loadConversations()
  }, [])

  // Load saved conversation ID from sessionStorage on mount
  useEffect(() => {
    const savedConvId = sessionStorage.getItem('currentConversationId')
    if (savedConvId) {
      loadConversation(savedConvId)
    }
  }, [])

  // Save current conversation ID to sessionStorage when it changes
  useEffect(() => {
    if (conversationId) {
      sessionStorage.setItem('currentConversationId', conversationId)
    }
  }, [conversationId])

  const loadConversations = async () => {
    setLoadingConversations(true)
    try {
      const response = await chatApi.getConversations(1, 50)
      setConversations(response.data.conversations || [])
    } catch (error) {
      console.error('Failed to load conversations:', error)
    } finally {
      setLoadingConversations(false)
    }
  }

  const loadConversation = useCallback(async (id: string) => {
    try {
      const response = await chatApi.getConversation(id)
      const conv = response.data
      setConversationId(id)

      // Convert messages from API format to local format
      const loadedMessages: Message[] = (conv.messages || []).map((msg: { id?: string; role: string; content: string; citations?: Citation[] }) => ({
        id: msg.id || Date.now().toString(),
        role: msg.role as 'user' | 'assistant',
        content: msg.content,
        citations: msg.citations,
      }))

      setMessages(loadedMessages)
    } catch (error) {
      console.error('Failed to load conversation:', error)
      // Clear invalid conversation ID
      sessionStorage.removeItem('currentConversationId')
      setConversationId(null)
      setMessages([])
    }
  }, [])

  const startNewConversation = async () => {
    try {
      const response = await chatApi.createConversation()
      const newConvId = response.data.id
      setConversationId(newConvId)
      setMessages([])
      sessionStorage.setItem('currentConversationId', newConvId)

      // Refresh conversation list
      loadConversations()
    } catch (error) {
      console.error('Failed to create conversation:', error)
    }
  }

  const deleteConversation = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation()
    try {
      await chatApi.deleteConversation(id)

      // If we deleted the current conversation, clear it
      if (id === conversationId) {
        setConversationId(null)
        setMessages([])
        sessionStorage.removeItem('currentConversationId')
      }

      // Refresh conversation list
      loadConversations()
    } catch (error) {
      console.error('Failed to delete conversation:', error)
    }
  }

  const sendMessage = async () => {
    if (!input.trim() || loading) return

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: input,
    }

    setMessages((prev) => [...prev, userMessage])
    setInput('')
    setLoading(true)

    try {
      // Create conversation if not exists, use local variable to avoid race condition
      let activeConversationId: string
      if (conversationId) {
        activeConversationId = conversationId
      } else {
        const convResponse = await chatApi.createConversation()
        activeConversationId = convResponse.data.id
        setConversationId(activeConversationId)
        sessionStorage.setItem('currentConversationId', activeConversationId)
      }

      const response = await chatApi.sendMessage(
        activeConversationId,
        input,
        { max_results: 5 }
      )

      const assistantMessage: Message = {
        id: response.data.id,
        role: 'assistant',
        content: response.data.content,
        citations: response.data.citations,
      }

      setMessages((prev) => [...prev, assistantMessage])

      // Refresh conversation list to update titles/timestamps
      loadConversations()
    } catch (error) {
      console.error('Failed to send message:', error)
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now().toString(),
          role: 'assistant',
          content: 'Sorry, I encountered an error. Please try again.',
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr)
    const now = new Date()
    const diffDays = Math.floor((now.getTime() - date.getTime()) / (1000 * 60 * 60 * 24))

    if (diffDays === 0) return 'Today'
    if (diffDays === 1) return 'Yesterday'
    if (diffDays < 7) return `${diffDays} days ago`
    return date.toLocaleDateString()
  }

  return (
    <div className="flex h-full">
      {/* Conversation Sidebar */}
      <div className={`${sidebarOpen ? 'w-64' : 'w-0'} transition-all duration-300 overflow-hidden border-r border-slate-700 bg-slate-900 flex flex-col`}>
        <div className="p-3 border-b border-slate-700">
          <button
            onClick={startNewConversation}
            className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-primary-600 hover:bg-primary-700 text-white rounded-lg transition-colors text-sm"
          >
            <Plus size={16} />
            New Chat
          </button>
        </div>

        <div className="flex-1 overflow-y-auto">
          {loadingConversations ? (
            <div className="p-4 text-center text-slate-400 text-sm">Loading...</div>
          ) : conversations.length === 0 ? (
            <div className="p-4 text-center text-slate-400 text-sm">No conversations yet</div>
          ) : (
            <div className="py-2">
              {conversations.map((conv) => (
                <div
                  key={conv.id}
                  onClick={() => loadConversation(conv.id)}
                  className={`group px-3 py-2 mx-2 rounded-lg cursor-pointer flex items-center gap-2 ${
                    conv.id === conversationId
                      ? 'bg-slate-700 text-white'
                      : 'text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  <MessageSquare size={14} className="flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="truncate text-sm">{conv.title || 'New conversation'}</div>
                    <div className="text-xs text-slate-500">{formatDate(conv.updated_at || conv.created_at)}</div>
                  </div>
                  <button
                    onClick={(e) => deleteConversation(conv.id, e)}
                    className="opacity-0 group-hover:opacity-100 p-1 hover:text-red-400 transition-opacity"
                    title="Delete conversation"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Sidebar Toggle */}
      <button
        onClick={() => setSidebarOpen(!sidebarOpen)}
        className="absolute left-0 top-1/2 -translate-y-1/2 z-10 p-1 bg-slate-700 hover:bg-slate-600 rounded-r-lg text-slate-300"
        style={{ left: sidebarOpen ? '256px' : '0' }}
      >
        {sidebarOpen ? <ChevronLeft size={16} /> : <ChevronRight size={16} />}
      </button>

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-slate-700">
          <h2 className="text-lg font-semibold text-white">Code Chat</h2>
          <button
            onClick={startNewConversation}
            className="flex items-center gap-2 px-4 py-2 bg-primary-600 hover:bg-primary-700 text-white rounded-lg transition-colors"
          >
            <Plus size={18} />
            New Chat
          </button>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-center">
              <Code size={48} className="text-slate-500 mb-4" />
              <h3 className="text-xl font-medium text-white mb-2">
                Ask about your synced repositories
              </h3>
              <p className="text-slate-400 max-w-md">
                I can help you understand code, find implementations, and answer
                questions about repositories you've synced. If no repositories are
                synced yet, go to the Repositories tab to sync some first.
              </p>
            </div>
          ) : (
            messages.map((message) => (
              <div
                key={message.id}
                className={`flex ${
                  message.role === 'user' ? 'justify-end' : 'justify-start'
                }`}
              >
                <div
                  className={`max-w-3xl rounded-xl p-4 ${
                    message.role === 'user'
                      ? 'bg-primary-600 text-white'
                      : 'bg-slate-800 text-slate-100'
                  }`}
                >
                  <ReactMarkdown
                    components={{
                      code({ className, children, ...props }) {
                        const match = /language-(\w+)/.exec(className || '')
                        const isInline = !match
                        return !isInline && match ? (
                          <SyntaxHighlighter
                            style={oneDark as Record<string, React.CSSProperties>}
                            language={match[1]}
                            PreTag="div"
                          >
                            {String(children).replace(/\n$/, '')}
                          </SyntaxHighlighter>
                        ) : (
                          <code className="bg-slate-700 px-1 rounded" {...props}>
                            {children}
                          </code>
                        )
                      },
                    }}
                  >
                    {message.content}
                  </ReactMarkdown>

                  {/* Citations */}
                  {message.citations && message.citations.length > 0 && (
                    <div className="mt-4 pt-4 border-t border-slate-600">
                      <p className="text-sm text-slate-400 mb-2">Sources:</p>
                      <div className="space-y-1">
                        {message.citations.map((citation, idx) => (
                          <div
                            key={idx}
                            className="text-xs text-slate-400 hover:text-primary-400 cursor-pointer"
                          >
                            {citation.repository}/{citation.file_path}:{citation.start_line}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {loading && (
            <div className="flex justify-start">
              <div className="bg-slate-800 rounded-xl p-4">
                <div className="flex space-x-2">
                  <div className="w-2 h-2 bg-slate-500 rounded-full animate-bounce" />
                  <div className="w-2 h-2 bg-slate-500 rounded-full animate-bounce delay-100" />
                  <div className="w-2 h-2 bg-slate-500 rounded-full animate-bounce delay-200" />
                </div>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input */}
        <div className="p-4 border-t border-slate-700">
          <div className="flex gap-4">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyPress={(e) => e.key === 'Enter' && sendMessage()}
              placeholder="Ask about the codebase..."
              className="flex-1 px-4 py-3 bg-slate-800 border border-slate-600 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-primary-500"
            />
            <button
              onClick={sendMessage}
              disabled={loading || !input.trim()}
              className="px-6 py-3 bg-primary-600 hover:bg-primary-700 text-white rounded-xl transition-colors disabled:opacity-50"
            >
              <Send size={20} />
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
