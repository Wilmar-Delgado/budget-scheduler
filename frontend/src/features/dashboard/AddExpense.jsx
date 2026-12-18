import { useLayoutEffect, useRef, useState } from 'react'
import { DollarSign, Plus, ReceiptText, X } from 'lucide-react'
import { Button, Input } from '../../components/ui/Controls'
import { addExpense } from '../../api/dashboard'
import { errorMessage } from '../../api/client'
import { payday } from '../../utils/format'
import Select from '../../components/ui/Select'
import { expenseCategories } from '../expenses/categories'
import ExpenseSchedule from './ExpenseSchedule'
import './expense-modal.css'

function expenseFields(form) {
  const data = new FormData(form)
  const fields = {
    name: data.get('name').trim(),
    category: data.get('category'),
    notes: data.get('notes').trim(),
    default_amount: data.get('default_amount'),
    is_recurring: data.has('is_recurring'),
    is_variable: data.has('is_variable'),
    is_flexible: data.has('is_flexible'),
  }
  for (const key of ['frequency', 'next_due_date', 'end_date', 'remaining_payments']) {
    if (data.get(key)) fields[key] = data.get(key)
  }
  return fields
}

function ExpenseForm({ checks, close, onSaved, saving, setSaving }) {
  const [error, setError] = useState('')
  const [recurring, setRecurring] = useState(false)
  const [check, setCheck] = useState(checks[0])
  const pending = useRef(false)

  async function submit(event) {
    event.preventDefault()
    if (pending.current) return
    const fields = expenseFields(event.currentTarget)
    pending.current = true
    setSaving(true)
    setError('')
    try {
      await addExpense(check, fields)
      close()
      onSaved()
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      pending.current = false
      setSaving(false)
    }
  }

  return <form onSubmit={submit} aria-busy={saving}
    onInvalid={event => {
      const details = event.target.closest('details')
      if (details) details.open = true
    }}>
    <div className="expense-heading">
      <div>
        <small>New expense</small>
        <h2 id="expense-title">Add an expense</h2>
        <p>Plan a payment and choose how often it repeats.</p>
      </div>
      <Button aria-label="Close" disabled={saving} onClick={close}><X /></Button>
    </div>
    <fieldset disabled={saving} className="expense-body">
      <Input label="Expense name" id="expense-name" name="name" icon={ReceiptText} required
        maxLength={150} pattern=".*\S.*" title="Enter an expense name" placeholder="e.g. Internet bill" />
      <div className="expense-grid">
        <Input label="Amount (CAD)" id="amount" name="default_amount" icon={DollarSign}
          inputMode="decimal" pattern="(?=.*[1-9])[0-9]{1,8}([.][0-9]{1,2})?"
          title="Enter a positive amount with up to eight digits and two decimal places" placeholder="0.00" required />
        <Select label={recurring ? 'Start from paycheck' : 'Paycheck'} name="paycheck" required
          value={String(check.id)} onValueChange={id => setCheck(checks.find(item => String(item.id) === id))}
          options={checks.map(item => ({
            value: String(item.id),
            label: `Group ${item.group} · ${payday(item.pay_date)}`,
          }))} />
      </div>
      <Select label="Category (optional)" name="category" defaultValue="Other"
        options={expenseCategories.map(category => ({ value: category, label: category }))} />
      <ExpenseSchedule recurring={recurring} setRecurring={setRecurring} payDate={check.pay_date} />
    </fieldset>
    <div className="expense-actions">
      {error && <p role="alert">{error}</p>}
      <Button disabled={saving} onClick={close}>Cancel</Button>
      <Button type="submit" disabled={saving}><Plus />{saving ? 'Adding…' : 'Add Expense'}</Button>
    </div>
  </form>
}

export default function AddExpense({ checks, onSaved, busy }) {
  const dialog = useRef(null)
  const [open, setOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const eligible = checks.filter(check => check.status === 'upcoming')

  useLayoutEffect(() => {
    if (open) {
      dialog.current.showModal()
      dialog.current.querySelector("#expense-name").focus()
    }
  }, [open])

  return <>
    <Button className="primary" disabled={!eligible.length} aria-disabled={busy} onClick={() => { if (!busy) setOpen(true) }}>
      <Plus />Add Expense
    </Button>
    <dialog ref={dialog} className="expense-modal" aria-labelledby="expense-title"
      onCancel={event => { if (saving) event.preventDefault() }} onClose={() => setOpen(false)}>
      {open && <ExpenseForm checks={eligible} close={() => dialog.current.close()}
        onSaved={onSaved} saving={saving} setSaving={setSaving} />}
    </dialog>
  </>
}
