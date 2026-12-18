import { useEffect, useState } from 'react'
import { ReceiptText, Search } from 'lucide-react'
import { listExpenses, updateExpense } from '../../api/expenses'
import { errorMessage } from '../../api/client'
import { Button, Card, EmptyState, Input, LoadingState, PageHeader } from '../../components/ui/Controls'
import Select from '../../components/ui/Select'
import { money } from '../../utils/format'
import ExpenseModal from './ExpenseModal'
import { characteristics, frequencies, groups } from './options'
import './expenses.css'

const statuses = [
  { value: 'active', label: 'Active' },
  { value: 'archived', label: 'Archived' },
  { value: 'all', label: 'All statuses' },
]
const filters = [{ value: '', label: 'All' }, ...characteristics]

function ExpenseTable({ rows, onSaved, restore, restoring }) {
  return <table className="expense-table" aria-label="Expense definitions">
    <thead><tr>
      <th>Expense</th><th>Default amount</th><th>Frequency</th><th>Group</th>
      <th>Characteristics</th><th>Status</th><th>Action</th>
    </tr></thead>
    <tbody>{rows.map(item => {
      const frequency = item.is_recurring && frequencies.find(option => option.value === item.frequency)
      const group = frequency?.value === 'per_paycheck' ? 'Both groups'
        : groups.find(option => option.value === item.default_group)?.label ?? '—'
      const schedule = !frequency ? 'One-time' : item.is_temporary ? 'Temporary' : 'Recurring'
      return <tr key={item.id}>
        <th scope="row">{item.name}<small>{item.category || 'Uncategorized'}</small></th>
        <td className="expense-amount">{money(item.default_amount)}</td>
        <td>{frequency?.label || 'One-time'}</td>
        <td>{group}</td>
        <td><div className="traits-list">
          <span>{schedule}</span>
          {item.is_variable && <span>Variable</span>}
          {item.is_flexible && <span>Flexible</span>}
        </div></td>
        <td><span className={'library-status' + (item.is_active ? ' active' : '')}>
          {item.is_active ? 'Active' : 'Archived'}
        </span></td>
        <td>{item.is_active ? <ExpenseModal expense={item} onSaved={onSaved} />
          : <Button disabled={restoring != null} onClick={() => restore(item)} aria-label={'Restore ' + item.name}>
              {restoring === item.id ? 'Restoring…' : 'Restore'}
            </Button>}</td>
      </tr>
    })}</tbody>
  </table>
}

export default function Expenses() {
  const [items, setItems] = useState(null)
  const [attempt, setAttempt] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [restoring, setRestoring] = useState(null)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('')
  const [status, setStatus] = useState('active')

  useEffect(() => {
    const controller = new AbortController()
    listExpenses(controller.signal).then(setItems).catch(error => {
      if (!controller.signal.aborted) setError(errorMessage(error))
    })
    return () => controller.abort()
  }, [attempt])

  function saved(item, action) {
    setItems(current => [...current.filter(row => row.id !== item.id), item]
      .sort((a, b) => a.name.localeCompare(b.name)))
    setError('')
    setMessage(item.name + ' ' + action + '.')
  }

  async function restore(item) {
    setRestoring(item.id)
    setMessage('')
    try {
      saved(await updateExpense(item.id, { is_active: true }), 'restored')
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setRestoring(null)
    }
  }

  const term = query.trim().toLowerCase()
  const rows = items?.filter(item =>
    (status === 'all' || item.is_active === (status === 'active')) &&
    (!filter || item[filter]) &&
    [item.name, item.category].some(value => value.toLowerCase().includes(term))
  )

  return <div className="library">
    <div className="library-heading">
      <div>
        <span>Expense library</span>
        <PageHeader title="Manage your expenses">Update recurring expenses and keep your budget organized.</PageHeader>
      </div>
      <ExpenseModal onSaved={saved} busy={!items} />
    </div>
    <div role="status" className="library-feedback">{message}</div>
    {error && <div className="row" role="alert">{error}
      {!items && <Button onClick={() => { setError(''); setAttempt(attempt + 1) }}>Retry</Button>}
    </div>}
    {!items && !error && <LoadingState>Loading expenses…</LoadingState>}
    {items && <Card className="library-panel">
      <div className="library-tools">
        <Input icon={Search} type="search" label="Search expenses" id="expense-search"
          placeholder="Search by name or category" value={query} onChange={event => setQuery(event.target.value)} />
        <Select label="Status" options={statuses} value={status} onValueChange={setStatus} />
        <div className="library-filters" role="group" aria-label="Characteristics">
          {filters.map(option => <Button key={option.value} aria-pressed={filter === option.value}
            onClick={() => setFilter(option.value)}>{option.label}</Button>)}
        </div>
      </div>
      {rows.length ? <ExpenseTable rows={rows} onSaved={saved} restore={restore} restoring={restoring} />
        : <EmptyState icon={ReceiptText} title={items.length ? 'No matching expenses' : 'No expenses yet'}>
            {items.length ? 'Try another name, category, characteristic or status.' : 'Add an expense to start your library.'}
          </EmptyState>}
    </Card>}
  </div>
}
