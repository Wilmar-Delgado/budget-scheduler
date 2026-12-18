import { useContext, useEffect, useRef, useState } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Banknote, CalendarDays, LayoutDashboard, LogOut, Menu, ReceiptText, Settings, X } from 'lucide-react'
import { AuthContext } from '../../context/AuthContext'
import { errorMessage } from '../../api/client'
import { Brand, Button } from '../ui/Controls'

const links = [
  ['/', 'Dashboard', LayoutDashboard],
  ['/expenses', 'Manage Expenses', ReceiptText],
  ['/paychecks', 'Paycheck History', Banknote],
  ['/settings', 'Settings', Settings],
]

function Sidebar({ close }) {
  const { user, logout } = useContext(AuthContext)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function signOut() {
    setBusy(true)
    try {
      await logout()
    } catch (error) {
      setError(errorMessage(error))
      setBusy(false)
    }
  }

  return <div className="sidebar">
    <div className="row"><Brand />{close && <Button aria-label="Close navigation" onClick={close}><X /></Button>}</div>
    <nav aria-label="Main">
      {links.map(([path, label, Icon]) =>
        <NavLink key={path} to={path} onClick={close}><Icon />{label}</NavLink>
      )}
    </nav>
    <footer>
      <div className="profile">
        <span className="avatar">{user.display_name[0].toUpperCase()}</span>
        <div><strong>{user.display_name}</strong><small>{user.email || '@' + user.username}</small></div>
      </div>
      {error && <p role="alert">{error}</p>}
      <Button disabled={busy} onClick={signOut}><LogOut />{busy ? 'Logging out…' : 'Log out'}</Button>
    </footer>
  </div>
}

export default function Layout() {
  const { user } = useContext(AuthContext)
  const location = useLocation()
  const drawer = useRef(null)
  const main = useRef(null)
  const title = links.find(([path]) => path === location.pathname)?.[1]

  useEffect(() => {
    drawer.current?.close()
    main.current?.focus()
  }, [location])

  useEffect(() => {
    const desktop = window.matchMedia('(min-width: 761px)')
    function resize() {
      if (desktop.matches) drawer.current?.close()
    }
    desktop.addEventListener('change', resize)
    return () => desktop.removeEventListener('change', resize)
  }, [])

  if (!user) return <Navigate replace to="/login" state={{ from: location }} />
  return <div className="shell">
    <aside><Sidebar /></aside>
    <dialog ref={drawer} aria-label="Navigation"><Sidebar close={() => drawer.current.close()} /></dialog>
    <div className="workspace">
      <header className="topbar row">
        <Button aria-label="Open navigation" aria-haspopup="dialog" onClick={() => drawer.current.showModal()}><Menu /></Button>
        <strong>{title}</strong>
        <time><CalendarDays />{new Date().toLocaleDateString('en-US', { dateStyle: 'medium' })}</time>
      </header>
      <main ref={main} tabIndex={-1}><Outlet /></main>
    </div>
  </div>
}
