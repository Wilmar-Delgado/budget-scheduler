import { useEffect, useState } from 'react'
import { api, errorMessage } from '../api/client'
import * as auth from '../api/auth'
import { Button, LoadingState } from '../components/ui/Controls'
import { AuthContext } from './AuthContext'

export default function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const id = api.interceptors.response.use(undefined, error => {
      if (error.response?.status === 401) setUser(null)
      return Promise.reject(error)
    })
    auth.currentUser(controller.signal)
      .then(setUser)
      .catch(error => {
        if (!controller.signal.aborted && error.response?.status !== 401) {
          setError(errorMessage(error))
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setChecking(false)
      })
    return () => {
      controller.abort()
      api.interceptors.response.eject(id)
    }
  }, [])

  async function login(credentials) {
    setUser(await auth.login(credentials))
  }

  async function logout() {
    await auth.logout()
    setUser(null)
  }

  if (checking) return <LoadingState />
  if (error) return <main className="center"><p role="alert">{error}</p>
    <Button onClick={() => window.location.reload()}>Retry</Button></main>

  return <AuthContext.Provider value={{ user, login, logout }}>{children}</AuthContext.Provider>
}
