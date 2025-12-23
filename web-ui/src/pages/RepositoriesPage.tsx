import { useState, useEffect } from 'react'
import {
  FolderGit2,
  RefreshCw,
  Star,
  GitFork,
  FileCode,
  Search,
  PlayCircle,
  CheckCircle,
  AlertCircle,
  Clock,
  Loader2,
  X,
} from 'lucide-react'
import { repositoryApi } from '../services/api'

interface Repository {
  id: string
  name: string
  full_name: string
  description: string | null
  url: string
  languages: string[]
  stars: number
  forks: number
  sync_status: string
  last_sync_at: string | null
  file_count: number
  chunk_count: number
  sync_progress?: number  // Progress percentage during sync
}

export default function RepositoriesPage() {
  const [repositories, setRepositories] = useState<Repository[]>([])
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState<string | null>(null)
  const [discovering, setDiscovering] = useState(false)
  const [syncingAll, setSyncingAll] = useState(false)
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  useEffect(() => {
    loadRepositories()
  }, [])

  // Auto-hide success messages after 5 seconds, but keep error messages visible
  useEffect(() => {
    if (message && message.type === 'success') {
      const timer = setTimeout(() => setMessage(null), 5000)
      return () => clearTimeout(timer)
    }
  }, [message])

  const loadRepositories = async () => {
    try {
      const response = await repositoryApi.list(1, 100)
      const repos: Repository[] = response.data.repositories
      setRepositories(repos)

      // If any repos are syncing, start polling for progress
      const hasSyncing = repos.some(
        (r) => r.sync_status === 'syncing' || r.sync_status === 'pending'
      )
      if (hasSyncing) {
        pollForUpdates()
      }
    } catch (error) {
      console.error('Failed to load repositories:', error)
      setMessage({ type: 'error', text: 'Failed to load repositories' })
    } finally {
      setLoading(false)
    }
  }

  const discoverRepositories = async () => {
    setDiscovering(true)
    setMessage(null)
    try {
      const response = await repositoryApi.discover(false)
      setMessage({
        type: 'success',
        text: `Discovered ${response.data.repositories_found} repositories`,
      })
      // Reload the list
      await loadRepositories()
    } catch (error: any) {
      console.error('Discovery failed:', error)
      setMessage({
        type: 'error',
        text: error.response?.data?.detail || 'Discovery failed',
      })
    } finally {
      setDiscovering(false)
    }
  }

  const syncAllRepositories = async () => {
    setSyncingAll(true)
    setMessage(null)
    try {
      const response = await repositoryApi.syncAll('full')
      setMessage({
        type: 'success',
        text: `Started sync for ${response.data.jobs_created} repositories`,
      })
      // Reload to show updated statuses
      await loadRepositories()
      // Start polling for updates
      pollForUpdates()
    } catch (error: any) {
      console.error('Sync all failed:', error)
      setMessage({
        type: 'error',
        text: error.response?.data?.detail || 'Sync all failed',
      })
    } finally {
      setSyncingAll(false)
    }
  }

  const syncRepository = async (id: string) => {
    setSyncing(id)
    setMessage(null)
    try {
      await repositoryApi.sync(id, 'full')
      setMessage({ type: 'success', text: 'Sync queued' })
      // Update local state immediately to show "pending" (queued) status
      setRepositories((prev) =>
        prev.map((r) => (r.id === id ? { ...r, sync_status: 'pending' } : r))
      )
      // Poll for status updates
      pollRepositoryStatus(id)
    } catch (error: any) {
      console.error('Sync failed:', error)
      setMessage({
        type: 'error',
        text: error.response?.data?.detail || 'Sync failed',
      })
      setSyncing(null)
    }
  }

  const pollRepositoryStatus = async (id: string) => {
    let retryCount = 0
    const maxRetries = 60 // 3 minutes max

    const checkStatus = async () => {
      retryCount++
      if (retryCount > maxRetries) {
        setSyncing(null)
        setMessage({ type: 'error', text: 'Sync status check timed out' })
        loadRepositories()
        return
      }

      try {
        const response = await repositoryApi.syncStatus(id)
        const status = response.data.status

        // Update local state with current status and progress
        const progress = response.data.progress_percentage
        setRepositories((prev) =>
          prev.map((r) => (r.id === id ? { ...r, sync_status: status, sync_progress: progress } : r))
        )

        if (status === 'completed' || status === 'failed') {
          loadRepositories()
          setSyncing(null)
          if (status === 'completed') {
            setMessage({ type: 'success', text: 'Sync completed successfully' })
          } else {
            setMessage({ type: 'error', text: response.data.error_message || 'Sync failed' })
          }
        } else {
          setTimeout(checkStatus, 3000)
        }
      } catch (error) {
        // Job might not be found yet, retry
        setTimeout(checkStatus, 3000)
      }
    }
    checkStatus()
  }

  const pollForUpdates = () => {
    let iterations = 0
    const maxIterations = 60 // 3 minutes max

    const checkUpdates = async () => {
      iterations++
      try {
        const response = await repositoryApi.list(1, 100)
        const updatedRepos: Repository[] = response.data.repositories

        // Fetch progress for syncing repos
        const syncingRepos = updatedRepos.filter(
          (r) => r.sync_status === 'syncing' || r.sync_status === 'pending'
        )

        // Fetch progress for each syncing repo
        const progressPromises = syncingRepos.map(async (repo) => {
          try {
            const statusResponse = await repositoryApi.syncStatus(repo.id)
            return { id: repo.id, progress: statusResponse.data.progress_percentage }
          } catch {
            return { id: repo.id, progress: undefined }
          }
        })

        const progressResults = await Promise.all(progressPromises)
        const progressMap = new Map(progressResults.map((r) => [r.id, r.progress]))

        // Merge progress into repos
        const reposWithProgress = updatedRepos.map((r) => ({
          ...r,
          sync_progress: progressMap.get(r.id),
        }))

        setRepositories(reposWithProgress)

        // Check if any repos are still syncing
        if (syncingRepos.length > 0 && iterations < maxIterations) {
          setTimeout(checkUpdates, 3000)
        }
      } catch (error) {
        console.error('Failed to poll for updates:', error)
        if (iterations < maxIterations) {
          setTimeout(checkUpdates, 3000)
        }
      }
    }
    setTimeout(checkUpdates, 3000)
  }

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <CheckCircle size={14} className="text-green-400" />
      case 'syncing':
        return <Loader2 size={14} className="text-yellow-400 animate-spin" />
      case 'failed':
        return <AlertCircle size={14} className="text-red-400" />
      case 'pending':
        return <Clock size={14} className="text-blue-400 animate-pulse" />
      case 'not_synced':
        return <Clock size={14} className="text-slate-400" />
      default:
        return <Clock size={14} className="text-slate-400" />
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return 'text-green-400'
      case 'syncing':
        return 'text-yellow-400'
      case 'failed':
        return 'text-red-400'
      case 'pending':
        return 'text-blue-400'
      case 'not_synced':
        return 'text-slate-400'
      default:
        return 'text-slate-400'
    }
  }

  const getStatusLabel = (status: string, progress?: number) => {
    switch (status) {
      case 'completed':
        return 'Synced'
      case 'syncing':
        return progress !== undefined ? `Syncing ${progress.toFixed(1)}%` : 'Syncing...'
      case 'failed':
        return 'Failed'
      case 'pending':
        return 'Queued'
      case 'not_synced':
        return 'Not Synced'
      default:
        return status
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <Loader2 className="animate-spin text-primary-400" size={32} />
        <span className="ml-2 text-slate-400">Loading repositories...</span>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full">
      {/* Header with actions */}
      <div className="p-4 border-b border-slate-700">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-lg font-semibold text-white">Repositories</h2>
            <p className="text-sm text-slate-400">
              {repositories.length} repositories indexed
            </p>
          </div>

          {/* Action buttons */}
          <div className="flex gap-2">
            <button
              onClick={discoverRepositories}
              disabled={discovering}
              className="flex items-center gap-2 px-4 py-2 bg-primary-600 hover:bg-primary-700 text-white rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {discovering ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <Search size={16} />
              )}
              {discovering ? 'Discovering...' : 'Discover Repos'}
            </button>

            <button
              onClick={syncAllRepositories}
              disabled={syncingAll || repositories.length === 0}
              className="flex items-center gap-2 px-4 py-2 bg-green-600 hover:bg-green-700 text-white rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {syncingAll ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <PlayCircle size={16} />
              )}
              {syncingAll ? 'Starting...' : 'Sync All'}
            </button>
          </div>
        </div>

        {/* Status message */}
        {message && (
          <div
            className={`p-3 rounded-lg flex items-center justify-between ${
              message.type === 'success'
                ? 'bg-green-500/20 border border-green-500/50 text-green-400'
                : 'bg-red-500/20 border border-red-500/50 text-red-400'
            }`}
          >
            <div className="flex items-center gap-2 flex-1 select-text">
              {message.type === 'success' ? (
                <CheckCircle size={16} className="flex-shrink-0" />
              ) : (
                <AlertCircle size={16} className="flex-shrink-0" />
              )}
              <span className="break-all">{message.text}</span>
            </div>
            <button
              onClick={() => setMessage(null)}
              className="ml-2 p-1 hover:bg-white/10 rounded transition-colors flex-shrink-0"
              title="Dismiss"
            >
              <X size={14} />
            </button>
          </div>
        )}
      </div>

      {/* Repository list */}
      <div className="flex-1 overflow-y-auto p-4">
        {repositories.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-slate-400">
            <FolderGit2 size={48} className="mb-4 opacity-50" />
            <p className="text-lg mb-2">No repositories indexed yet</p>
            <p className="text-sm mb-4">
              Click "Discover Repos" to find repositories from your GitHub organization
            </p>
            <button
              onClick={discoverRepositories}
              disabled={discovering}
              className="flex items-center gap-2 px-4 py-2 bg-primary-600 hover:bg-primary-700 text-white rounded-lg transition-colors disabled:opacity-50"
            >
              {discovering ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <Search size={16} />
              )}
              {discovering ? 'Discovering...' : 'Discover Repos'}
            </button>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {repositories.map((repo) => (
              <div
                key={repo.id}
                className="bg-slate-800 rounded-xl p-4 border border-slate-700 hover:border-slate-600 transition-colors"
              >
                {/* Header */}
                <div className="flex items-start justify-between mb-3">
                  <div className="flex items-center gap-2 min-w-0 flex-1">
                    <FolderGit2 size={20} className="text-primary-400 flex-shrink-0" />
                    <a
                      href={repo.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-medium text-white hover:text-primary-400 truncate"
                      title={repo.full_name}
                    >
                      {repo.name}
                    </a>
                  </div>
                  <button
                    onClick={() => syncRepository(repo.id)}
                    disabled={syncing === repo.id || repo.sync_status === 'syncing' || repo.sync_status === 'pending'}
                    className="p-2 hover:bg-slate-700 rounded-lg transition-colors disabled:opacity-50 flex-shrink-0"
                    title={repo.sync_status === 'pending' ? 'Sync queued' : 'Sync repository'}
                  >
                    <RefreshCw
                      size={16}
                      className={`text-slate-400 ${
                        syncing === repo.id || repo.sync_status === 'syncing'
                          ? 'animate-spin'
                          : ''
                      }`}
                    />
                  </button>
                </div>

                {/* Description */}
                {repo.description && (
                  <p className="text-sm text-slate-400 mb-3 line-clamp-2" title={repo.description}>
                    {repo.description}
                  </p>
                )}

                {/* Languages */}
                {repo.languages.length > 0 && (
                  <div className="flex flex-wrap gap-1 mb-3">
                    {repo.languages.slice(0, 5).map((lang) => (
                      <span
                        key={lang}
                        className="px-2 py-0.5 bg-slate-700 rounded text-xs text-slate-300"
                      >
                        {lang}
                      </span>
                    ))}
                    {repo.languages.length > 5 && (
                      <span className="px-2 py-0.5 bg-slate-700 rounded text-xs text-slate-400">
                        +{repo.languages.length - 5}
                      </span>
                    )}
                  </div>
                )}

                {/* Stats */}
                <div className="flex items-center gap-4 text-sm text-slate-400">
                  <div className="flex items-center gap-1" title="Stars">
                    <Star size={14} />
                    {repo.stars.toLocaleString()}
                  </div>
                  <div className="flex items-center gap-1" title="Forks">
                    <GitFork size={14} />
                    {repo.forks.toLocaleString()}
                  </div>
                  <div className="flex items-center gap-1" title="Indexed files">
                    <FileCode size={14} />
                    {repo.file_count.toLocaleString()} files
                  </div>
                </div>

                {/* Sync status */}
                <div className="mt-3 pt-3 border-t border-slate-700 flex items-center justify-between">
                  <div className="flex items-center gap-1.5">
                    {getStatusIcon(repo.sync_status)}
                    <span className={`text-xs ${getStatusColor(repo.sync_status)}`}>
                      {getStatusLabel(repo.sync_status, repo.sync_progress)}
                    </span>
                  </div>
                  {repo.last_sync_at && (
                    <span className="text-xs text-slate-500" title={new Date(repo.last_sync_at).toLocaleString()}>
                      {new Date(repo.last_sync_at).toLocaleDateString()}
                    </span>
                  )}
                </div>

                {/* Chunk count */}
                {repo.chunk_count > 0 && (
                  <div className="mt-2 text-xs text-slate-500">
                    {repo.chunk_count.toLocaleString()} code chunks indexed
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
