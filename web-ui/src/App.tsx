import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout'
import ChatPage from './pages/ChatPage'
import SearchPage from './pages/SearchPage'
import RepositoriesPage from './pages/RepositoriesPage'
import LoginPage from './pages/LoginPage'
import { useAuthStore } from './stores/authStore'

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuthStore()
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" />
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <PrivateRoute>
              <Layout />
            </PrivateRoute>
          }
        >
          <Route index element={<ChatPage />} />
          <Route path="search" element={<SearchPage />} />
          <Route path="repositories" element={<RepositoriesPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
