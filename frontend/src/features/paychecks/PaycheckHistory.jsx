import { Fragment, useEffect, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react'
import { errorMessage } from '../../api/client'
import { getHistory, getPaycheck } from '../../api/paychecks'
import { Button, Card, EmptyState, LoadingState, PageHeader } from '../../components/ui/Controls'
import { money, payday } from '../../utils/format'
import PaycheckCard, { PaycheckStatusBadge } from '../dashboard/PaycheckCard'
import './history.css'

const periods = [
  ['all', 'All'],
  ['past', 'Past'],
  ['upcoming', 'Today & upcoming'],
]

function statusLabel(check, today) {
  const period = check.pay_date === today ? 'Today' : check.pay_date < today ? 'Past' : 'Upcoming'
  return check.status === 'received' ? period + ' · Received' : period
}

function PaycheckDetails({ id, today }) {
  const [check, setCheck] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getPaycheck(id, controller.signal).then(setCheck).catch(error => {
      if (!controller.signal.aborted) setError(errorMessage(error))
    })
    return () => controller.abort()
  }, [id, attempt])

  if (error) return <div className="row" role="alert">{error}
    <Button onClick={() => { setError(''); setAttempt(attempt + 1) }}>Retry</Button>
  </div>
  if (!check) return <LoadingState>Loading paycheck details…</LoadingState>
  return <PaycheckCard check={check} statusLabel={statusLabel(check, today)} />
}

function PaycheckHistoryTable({ checks, today, period }) {
  const [expanded, setExpanded] = useState(null)
  return <table className="timeline" aria-label="Paychecks">
    <thead><tr>
      <th aria-sort={period === 'past' ? 'descending' : 'ascending'}>Paycheck date</th><th>Net income</th><th>Planned</th><th>Remaining</th>
      <th>Status</th><th>Action</th>
    </tr></thead>
    <tbody>{checks.map(check => {
      const open = expanded === check.id
      const date = payday(check.pay_date)
      return <Fragment key={check.id}>
        <tr className="timeline-row" data-expanded={open}>
          <th scope="row">{date}<small>Group {check.group}</small></th>
          <td data-label="Net income">{money(check.net_amount)}</td>
          <td data-label="Planned">{money(check.planned_total)}</td>
          <td data-label="Remaining" className={String(check.remaining_available).startsWith('-') ? 'negative' : 'balance'}>
            {money(check.remaining_available)}
          </td>
          <td><PaycheckStatusBadge status={check.display_status}>
            {statusLabel(check, today)}
          </PaycheckStatusBadge></td>
          <td><Button aria-label={`Paycheck details for ${date}, Group ${check.group}`}
            aria-expanded={open} onClick={() => setExpanded(open ? null : check.id)}>
            <ChevronRight />
          </Button></td>
        </tr>
        {open && <tr className="timeline-detail"><td colSpan={6}>
          <PaycheckDetails id={check.id} today={today} />
        </td></tr>}
      </Fragment>
    })}</tbody>
  </table>
}

export default function PaycheckHistory() {
  const [query, setQuery] = useState({ page: 1, period: 'all' })
  const [result, setResult] = useState(null)
  const { page, period } = query
  const loading = result?.query !== query

  useEffect(() => {
    const controller = new AbortController()
    getHistory(query.page, query.period, controller.signal)
      .then(data => setResult({ query, data }))
      .catch(error => {
        if (!controller.signal.aborted) setResult({ query, error: errorMessage(error) })
      })
    return () => controller.abort()
  }, [query])

  return <div className="history">
    <div className="timeline-heading">
      <div>
        <span>Paycheck timeline</span>
        <PageHeader title="Paycheck history">Review past plans and see what's coming next.</PageHeader>
      </div>
      <div role="group" aria-label="Paycheck dates" className="timeline-filters">
        {periods.map(([value, label]) =>
          <Button key={value} aria-pressed={period === value}
            onClick={() => setQuery({ period: value, page: 1 })}>{label}</Button>)}
      </div>
    </div>
    <Card className="timeline-panel">
      {loading ? <LoadingState>Loading paychecks…</LoadingState>
        : result.error ? <div className="row" role="alert">{result.error}
            <Button onClick={() => setQuery({ ...query })}>Retry</Button>
          </div>
        : !result.data.results.length ? <EmptyState icon={CalendarDays} title="No paychecks found">
            {period === 'all' ? 'Paychecks will appear here once you generate them on the Dashboard.'
              : 'Try All to review other paycheck dates.'}
          </EmptyState>
        : <>
            <PaycheckHistoryTable period={period} checks={result.data.results} today={result.data.today} />
            <nav className="timeline-pages" aria-label="Paycheck history pages">
              <Button disabled={page === 1} onClick={() => setQuery({ period, page: page - 1 })}>
                <ChevronLeft />Previous
              </Button>
              <span role="status">Page {page} of {result.data.pages}</span>
              <Button disabled={page === result.data.pages} onClick={() => setQuery({ period, page: page + 1 })}>
                Next<ChevronRight />
              </Button>
            </nav>
          </>}
    </Card>
  </div>
}
