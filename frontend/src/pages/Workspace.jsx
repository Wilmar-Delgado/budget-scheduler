import { useContext } from 'react'
import { Banknote, ReceiptText } from 'lucide-react'
import { AuthContext } from '../context/AuthContext'
import { Card, EmptyState, PageHeader } from '../components/ui/Controls'


export function Expenses() {
  return <>
    <PageHeader title="Manage Expenses">Bills and recurring payments</PageHeader>
    <EmptyState icon={ReceiptText} title="Expense management is coming soon">
      You’ll be able to add expenses and track due dates here.
    </EmptyState>
  </>
}

export function Paychecks() {
  return <>
    <PageHeader title="Paycheck History">Past pay periods</PageHeader>
    <EmptyState icon={Banknote} title="Paycheck history is coming soon">
      You’ll be able to review previous paychecks and their allocations here.
    </EmptyState>
  </>
}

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
