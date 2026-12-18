import { useContext } from 'react'
import { AuthContext } from '../context/AuthContext'
import { Card, PageHeader } from '../components/ui/Controls'

export function Settings() {
  const { user } = useContext(AuthContext)
  return <>
    <PageHeader title="Settings">Your current account preferences</PageHeader>
    <Card>
      <div className="row"><h2>Preferences</h2><span className="badge">Read only</span></div>
      <dl>
        <dt>Currency</dt><dd>{user.currency}</dd>
        <dt>Date format</dt><dd>{user.date_format}</dd>
        <dt>Time zone</dt><dd>{user.timezone}</dd>
      </dl>
    </Card>
  </>
}
