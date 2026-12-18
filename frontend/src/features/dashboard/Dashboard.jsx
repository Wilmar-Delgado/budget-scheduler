import { useEffect, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight, CircleAlert, Wallet } from 'lucide-react'
import { getDashboard, generatePaychecks } from '../../api/dashboard'
import { errorMessage } from '../../api/client'
import { Button, Card, EmptyState, LoadingState } from '../../components/ui/Controls'
import { money, payday } from '../../utils/format'
import ExpenseModal from '../expenses/ExpenseModal'
import PaycheckCard from './PaycheckCard'
import './dashboard.css'

function PaycheckNavigator({ data, navigate, busy }) {
  return <nav aria-label="Paycheck periods">
    <Button disabled={busy || !data.has_previous} onClick={() => navigate(data.offset - 1)}>
      <ChevronLeft />Previous
    </Button>
    <Button disabled={busy || !data.has_next} onClick={() => navigate(data.offset + 1)}>
      Next<ChevronRight />
    </Button>
  </nav>
}

function BudgetSummary({ data }) {
  return <Card className="budget-summary">
    <div>
      <h2>Combined remaining</h2>
      <p>{data.healthy ? 'Within budget' : 'Over budget'} · CAD</p>
    </div>
    <strong className={data.healthy ? '' : 'negative'}>{money(data.combined_remaining)}</strong>
    <div className="next-pay"><small>Next payday</small>
      {data.next_payday ? payday(data.next_payday.pay_date) : 'None scheduled'}
    </div>
  </Card>
}

function Generate({ refresh }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function generate() {
    setBusy(true)
    try {
      await generatePaychecks()
      refresh()
    } catch (error) {
      setError(errorMessage(error))
      setBusy(false)
    }
  }
  return <>
    <EmptyState icon={CalendarDays} title="No paychecks yet">
      Generate upcoming paychecks from your active income profile.
    </EmptyState>
    {error && <p role="alert">{error}</p>}
    <Button disabled={busy} className="primary" onClick={generate}>
      {busy ? 'Generating…' : 'Generate upcoming paychecks'}
    </Button>
  </>
}

export default function Dashboard() {
  const [request, setRequest] = useState({ offset: 0 })
  const [result, setResult] = useState({})
  const { data, error } = result
  const busy = result.request !== request

  useEffect(() => {
    const controller = new AbortController()
    getDashboard(request.offset, controller.signal)
      .then(data => setResult({ request, data }))
      .catch(error => {
        if (!controller.signal.aborted) setResult({ request, error: errorMessage(error) })
      })
    return () => controller.abort()
  }, [request])

  function navigate(offset) {
    setRequest({ offset })
  }

  let controls
  let content
  if (busy && !data?.paychecks.length) {
    content = <LoadingState>Loading dashboard…</LoadingState>
  } else if (error) {
    content = <>
      <EmptyState icon={CircleAlert} title="Dashboard unavailable">{error}</EmptyState>
      <Button className="primary" onClick={() => navigate(request.offset)}>Retry</Button>
    </>
  } else if (!data.income_profile) {
    content = <EmptyState icon={Wallet} title="No active income profile">
      An active income profile is required before you can generate paychecks.
    </EmptyState>
  } else if (!data.paychecks.length) {
    content = <Generate refresh={() => navigate(0)} />
  } else {
    controls = (
      <div className="period-tools">
        <PaycheckNavigator data={data} navigate={navigate} busy={busy} />
        <ExpenseModal busy={busy} checks={data.paychecks} onSaved={() => navigate(data.offset)} />
      </div>
    )
    content = <>
      <div className="paychecks" aria-busy={busy}>
        {data.paychecks.map(check =>
          <PaycheckCard key={check.id} check={check} recurringIds={data.recurringIds} />
        )}
      </div>
      <BudgetSummary data={data} />
    </>
  }
  return <div className="dashboard">
    <header className="period-header">
      <div>
        <h1>Paychecks</h1>
        {controls && <div role="status" className="period-status">
          {busy ? 'Loading paychecks…' : data.paychecks.map(check => payday(check.pay_date)).join(' – ')}
        </div>}
      </div>
      {controls}
    </header>
    {content}
  </div>
}
