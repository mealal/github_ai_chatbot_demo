import { useState } from 'react'
import { Search, FileCode } from 'lucide-react'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { searchApi } from '../services/api'

interface SearchResult {
  chunk_id: string
  score: number
  content: string
  chunk_type: string
  name: string | null
  file_path: string
  repository: string
  language: string
  start_line: number
  end_line: number
}

export default function SearchPage() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [loading, setLoading] = useState(false)
  const [searchType, setSearchType] = useState('hybrid')
  const [languages, setLanguages] = useState<string[]>([])

  const handleSearch = async () => {
    if (!query.trim()) return

    setLoading(true)
    try {
      const response = await searchApi.search({
        query,
        search_type: searchType,
        filters: {
          languages: languages.length > 0 ? languages : undefined,
        },
        limit: 20,
      })
      setResults(response.data.results)
    } catch (error) {
      console.error('Search failed:', error)
    } finally {
      setLoading(false)
    }
  }

  const toggleLanguage = (lang: string) => {
    setLanguages((prev) =>
      prev.includes(lang) ? prev.filter((l) => l !== lang) : [...prev, lang]
    )
  }

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="p-4 border-b border-slate-700">
        <h2 className="text-lg font-semibold text-white mb-4">Code Search</h2>

        {/* Search bar */}
        <div className="flex gap-4 mb-4">
          <div className="flex-1 relative">
            <Search
              size={20}
              className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
            />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyPress={(e) => e.key === 'Enter' && handleSearch()}
              placeholder="Search code..."
              className="w-full pl-12 pr-4 py-3 bg-slate-800 border border-slate-600 rounded-xl text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-primary-500"
            />
          </div>
          <button
            onClick={handleSearch}
            disabled={loading}
            className="px-6 py-3 bg-primary-600 hover:bg-primary-700 text-white rounded-xl transition-colors disabled:opacity-50"
          >
            {loading ? 'Searching...' : 'Search'}
          </button>
        </div>

        {/* Filters */}
        <div className="flex items-center gap-4 flex-wrap">
          <div className="flex items-center gap-2">
            <span className="text-sm text-slate-400">Type:</span>
            <select
              value={searchType}
              onChange={(e) => setSearchType(e.target.value)}
              className="px-3 py-1 bg-slate-700 border border-slate-600 rounded-lg text-white text-sm"
            >
              <option value="hybrid">Hybrid</option>
              <option value="semantic">Semantic</option>
              <option value="keyword">Keyword</option>
            </select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-sm text-slate-400">Languages:</span>
            {['python', 'cpp', 'javascript', 'typescript', 'csharp'].map(
              (lang) => (
                <button
                  key={lang}
                  onClick={() => toggleLanguage(lang)}
                  className={`px-3 py-1 rounded-full text-xs font-medium transition-colors ${
                    languages.includes(lang)
                      ? 'bg-primary-600 text-white'
                      : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
                  }`}
                >
                  {lang}
                </button>
              )
            )}
          </div>
        </div>
      </div>

      {/* Results */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {results.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-center">
            <FileCode size={48} className="text-slate-500 mb-4" />
            <h3 className="text-xl font-medium text-white mb-2">
              Search the codebase
            </h3>
            <p className="text-slate-400 max-w-md">
              Use natural language or code patterns to find relevant code across
              Epic Games repositories.
            </p>
          </div>
        ) : (
          results.map((result) => (
            <div
              key={result.chunk_id}
              className="bg-slate-800 rounded-xl overflow-hidden"
            >
              {/* Result header */}
              <div className="flex items-center justify-between px-4 py-3 bg-slate-700/50">
                <div className="flex items-center gap-3">
                  <FileCode size={18} className="text-primary-400" />
                  <span className="text-sm text-white font-medium">
                    {result.repository}/{result.file_path}
                  </span>
                  <span className="text-xs text-slate-400">
                    Lines {result.start_line}-{result.end_line}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="px-2 py-1 bg-slate-600 rounded text-xs text-slate-300">
                    {result.language}
                  </span>
                  <span className="px-2 py-1 bg-slate-600 rounded text-xs text-slate-300">
                    {result.chunk_type}
                  </span>
                  <span className="text-xs text-slate-400">
                    Score: {(result.score * 100).toFixed(1)}%
                  </span>
                </div>
              </div>

              {/* Code content */}
              <div className="p-4">
                <SyntaxHighlighter
                  style={oneDark}
                  language={result.language}
                  showLineNumbers
                  startingLineNumber={result.start_line}
                  customStyle={{
                    margin: 0,
                    borderRadius: '0.5rem',
                    fontSize: '0.875rem',
                  }}
                >
                  {result.content}
                </SyntaxHighlighter>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
