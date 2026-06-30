import { useState, useCallback, useEffect } from 'react'
import { loginUser } from '../lib/api'

interface User {
  email: string
  name: string
}

export function useAuth() {
  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    const token = localStorage.getItem('access_token')
    if (token === 'mock_jwt_token') {
      setUser({ email: 'john@example.com', name: 'John Demo' })
    }
    setIsLoading(false)
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const data = await loginUser(email, password)
    localStorage.setItem('access_token', data.access_token)
    setUser({ email, name: email.split('@')[0] })
    return data
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('access_token')
    setUser(null)
    window.location.hash = '#/login'
  }, [])

  return {
    user,
    isLoading,
    isAuthenticated: !!user,
    login,
    logout,
  }
}
