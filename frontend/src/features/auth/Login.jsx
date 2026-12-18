import { useContext, useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { ArrowRight, Eye, EyeOff, LockKeyhole, UserRound } from 'lucide-react'
import { AuthContext } from '../../context/AuthContext'
import { errorMessage } from '../../api/client'
import { Brand, Button, Card, Input, PageHeader } from '../../components/ui/Controls'

export default function Login() {
  const { user, login } = useContext(AuthContext)
  const { state } = useLocation()
  const [visible, setVisible] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (user) return <Navigate replace to={state?.from ?? '/'} />

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await login(Object.fromEntries(new FormData(event.currentTarget)))
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  return <main className="center login">
    <Brand />
    <Card>
      <PageHeader title="Welcome back">Sign in to your Budget Scheduler account.</PageHeader>
      <form onSubmit={submit}>
        <Input icon={UserRound} id="username" name="username" label="Username or email"
          autoComplete="username" placeholder="Enter username or email" required />
        <Input icon={LockKeyhole} id="password" name="password" label="Password"
          type={visible ? 'text' : 'password'} autoComplete="current-password" placeholder="Enter password" required>
          <Button aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible(!visible)}>
            {visible ? <EyeOff /> : <Eye />}
          </Button>
        </Input>
        {error && <p role="alert">{error}</p>}
        <Button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'} <ArrowRight /></Button>
      </form>
    </Card>
  </main>
}
