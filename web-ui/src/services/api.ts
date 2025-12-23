import axios from 'axios'
import { useAuthStore } from '../stores/authStore'

const API_URL = import.meta.env.VITE_API_URL || '/api/v1'

const api = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Request interceptor to add auth token
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().accessToken
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Response interceptor for token refresh
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config

    // Skip token refresh for auth endpoints (login, register, refresh)
    const isAuthEndpoint = originalRequest.url?.includes('/auth/login') ||
                           originalRequest.url?.includes('/auth/register') ||
                           originalRequest.url?.includes('/auth/refresh')

    if (error.response?.status === 401 && !originalRequest._retry && !isAuthEndpoint) {
      originalRequest._retry = true

      try {
        const refreshToken = useAuthStore.getState().refreshToken
        if (!refreshToken) {
          throw new Error('No refresh token')
        }
        const response = await axios.post(`${API_URL}/auth/refresh`, {
          refresh_token: refreshToken,
        })

        const { access_token, refresh_token } = response.data
        useAuthStore.getState().setTokens(access_token, refresh_token)

        originalRequest.headers.Authorization = `Bearer ${access_token}`
        return api(originalRequest)
      } catch (refreshError) {
        useAuthStore.getState().logout()
        // Only redirect if not already on login page
        if (!window.location.pathname.includes('/login')) {
          window.location.href = '/login'
        }
        return Promise.reject(refreshError)
      }
    }

    return Promise.reject(error)
  }
)

// Auth endpoints
export const authApi = {
  login: (email: string, password: string) =>
    api.post('/auth/login', { email, password }),
  register: (email: string, name: string, password: string) =>
    api.post('/auth/register', { email, name, password }),
  me: (token?: string) =>
    api.get('/auth/me', token ? { headers: { Authorization: `Bearer ${token}` } } : {}),
}

// Search endpoints
export const searchApi = {
  search: (params: {
    query: string
    search_type?: string
    filters?: object
    limit?: number
  }) => api.post('/search', params),
}

// Chat endpoints
export const chatApi = {
  createConversation: (context?: object) =>
    api.post('/chat/conversations', { context }),
  getConversations: (page?: number, page_size?: number) =>
    api.get('/chat/conversations', { params: { page, page_size } }),
  getConversation: (id: string) => api.get(`/chat/conversations/${id}`),
  sendMessage: (conversationId: string, content: string, context_settings?: object) =>
    api.post(`/chat/conversations/${conversationId}/messages`, {
      content,
      context_settings,
    }),
  deleteConversation: (id: string) => api.delete(`/chat/conversations/${id}`),
}

// Repository endpoints
export const repositoryApi = {
  list: (page?: number, page_size?: number, language?: string) =>
    api.get('/repositories', { params: { page, page_size, language } }),
  get: (id: string) => api.get(`/repositories/${id}`),
  sync: (id: string, sync_type?: string) =>
    api.post(`/repositories/${id}/sync`, { sync_type }),
  syncStatus: (id: string) => api.get(`/repositories/${id}/sync/status`),
  discover: (force_refresh?: boolean) =>
    api.post('/repositories/discover', { force_refresh }),
  syncAll: (sync_type?: string) =>
    api.post('/repositories/sync-all', { sync_type }),
}

export default api
