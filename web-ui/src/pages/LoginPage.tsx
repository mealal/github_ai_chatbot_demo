import { useState, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuthStore } from '../stores/authStore'
import { authApi } from '../services/api'

export default function LoginPage() {
  const [isLogin, setIsLogin] = useState(true)
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const isSubmitting = useRef(false)

  const navigate = useNavigate()
  // Use shallow selector to only subscribe to the login function, avoiding re-renders from other state changes
  const login = useAuthStore((state) => state.login)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    // Prevent double submission
    if (isSubmitting.current || loading) {
      return
    }
    isSubmitting.current = true

    setError('')
    setLoading(true)

    try {
      if (isLogin) {
        const response = await authApi.login(email, password)
        const { access_token, refresh_token } = response.data

        // Get user info with the new token
        const userResponse = await authApi.me(access_token)
        login(userResponse.data, access_token, refresh_token)
      } else {
        await authApi.register(email, name, password)
        // Auto-login after registration
        const response = await authApi.login(email, password)
        const { access_token, refresh_token } = response.data
        const userResponse = await authApi.me(access_token)
        login(userResponse.data, access_token, refresh_token)
      }

      navigate('/')
    } catch (err: any) {
      console.error('Auth error:', err)
      console.error('Response data:', err.response?.data)
      const detail = err.response?.data?.detail
      let errorMessage = 'Authentication failed. Please try again.'

      if (detail) {
        // Handle both string and array of validation errors from FastAPI
        if (typeof detail === 'string') {
          errorMessage = detail
        } else if (Array.isArray(detail)) {
          // Pydantic validation errors: [{type, loc, msg, input}, ...]
          const messages = detail.map((e: any) => e.msg || e.message || 'Validation error')
          errorMessage = messages.join('. ')
        } else if (typeof detail === 'object' && detail.msg) {
          errorMessage = detail.msg
        } else {
          errorMessage = 'Validation error. Please check your input.'
        }
      } else if (err.code === 'ERR_NETWORK') {
        errorMessage = 'Network error. Please check your connection.'
      } else if (err.message) {
        errorMessage = err.message
      }

      console.error('Setting error message:', errorMessage)
      setError(errorMessage)
    } finally {
      setLoading(false)
      isSubmitting.current = false
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-900 px-4">
      <div className="max-w-md w-full space-y-8">
        <div className="text-center">
          <h1 className="text-3xl font-bold text-white">AI Code Search</h1>
          <p className="mt-2 text-slate-400">Epic Games Code Assistant</p>
        </div>

        <div className="bg-slate-800 rounded-xl p-8 shadow-lg">
          <div className="flex mb-6">
            <button
              type="button"
              className={`flex-1 py-2 text-center font-medium rounded-l-lg ${
                isLogin
                  ? 'bg-primary-600 text-white'
                  : 'bg-slate-700 text-slate-300'
              }`}
              onClick={() => setIsLogin(true)}
            >
              Sign In
            </button>
            <button
              type="button"
              className={`flex-1 py-2 text-center font-medium rounded-r-lg ${
                !isLogin
                  ? 'bg-primary-600 text-white'
                  : 'bg-slate-700 text-slate-300'
              }`}
              onClick={() => setIsLogin(false)}
            >
              Register
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-1">
                Email
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-4 py-2 bg-slate-700 border border-slate-600 rounded-lg text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-primary-500"
                placeholder="you@example.com"
                required
              />
            </div>

            {!isLogin && (
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-1">
                  Name
                </label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full px-4 py-2 bg-slate-700 border border-slate-600 rounded-lg text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-primary-500"
                  placeholder="Your name"
                  required
                />
              </div>
            )}

            <div>
              <label className="block text-sm font-medium text-slate-300 mb-1">
                Password
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-4 py-2 bg-slate-700 border border-slate-600 rounded-lg text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-primary-500"
                placeholder="••••••••"
                required
                minLength={8}
              />
            </div>

            {error && (
              <div className="p-3 bg-red-500/20 border border-red-500/50 rounded-lg text-red-400 text-sm">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2 bg-primary-600 hover:bg-primary-700 text-white font-medium rounded-lg transition-colors disabled:opacity-50"
            >
              {loading ? 'Please wait...' : isLogin ? 'Sign In' : 'Create Account'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
