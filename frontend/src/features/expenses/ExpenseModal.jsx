import { useLayoutEffect, useRef, useState } from 'react'
import { Archive, DollarSign, Pencil, Plus, ReceiptText, X } from 'lucide-react'
import { Button, Input } from '../../components/ui/Controls'
import Select from '../../components/ui/Select'
import { archiveExpense, createExpense, updateExpense } from '../../api/expenses'
import { errorMessage } from '../../api/client'
import { payday } from '../../utils/format'
import { expenseCategories } from './categories'
import { groups } from './options'
import ExpenseSchedule from './ExpenseSchedule'
import './expense-modal.css'

function expenseFields(form, expense) {
  const data = new FormData(form)
  const recurring = data.has('is_recurring')
  const fields = {
    name: data.get('name').trim(),
    category: data.get('category') || '',
    notes: data.get('notes').trim(),
    default_amount: data.get('default_amount'),
    is_recurring: recurring,
    is_variable: data.has('is_variable'),
    is_flexible: data.has('is_flexible'),
    frequency: recurring ? data.get('frequency') : 'once',
    next_due_date: data.get('next_due_date') || null,
    end_date: data.get('end_date') || null,
    remaining_payments: data.get('remaining_payments') || null,
  }
  if (data.has('default_group')) fields.default_group = data.get('default_group')
  if (expense) {
    // PATCH only changes, including explicit nulls for cleared schedule limits.
    if (!recurring && !expense.is_recurring) {
      delete fields.frequency
      delete fields.end_date
      delete fields.remaining_payments
    }
    for (const key of Object.keys(fields)) {
      if (String(fields[key]) === String(expense[key])) delete fields[key]
    }
  }
  return fields
}

function ExpenseForm({ checks, expense, close, onSaved, saving, setSaving }) {
  const [error, setError] = useState('')
  const [recurring, setRecurring] = useState(expense?.is_recurring ?? false)
  const [frequency, setFrequency] = useState(expense?.is_recurring && expense.frequency !== 'once' ? expense.frequency : 'monthly')
  const [group, setGroup] = useState(expense?.default_group ?? 'A')
  const [check, setCheck] = useState(checks[0])
  const pending = useRef(false)
  const categories = expense?.category && !expenseCategories.includes(expense.category)
    ? [expense.category, ...expenseCategories] : expenseCategories

  async function save(action, fields) {
    if (pending.current) return
    pending.current = true
    setSaving(true)
    setError('')
    try {
      let saved
      if (action === 'archived') saved = await archiveExpense(expense.id)
      else if (expense) saved = await updateExpense(expense.id, fields)
      else saved = await createExpense(fields, check)
      close()
      onSaved(saved, action)
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      pending.current = false
      setSaving(false)
    }
  }

  function archive() {
    if (window.confirm(`Archive “${expense.name}”? New payments will no longer be scheduled. All existing payments, including future ones, will remain. Unsaved edits will be discarded.`)) {
      save('archived')
    }
  }

  return <form onSubmit={event => {
    event.preventDefault()
    save(expense ? 'updated' : 'added', expenseFields(event.currentTarget, expense))
  }} aria-busy={saving}
    onInvalid={event => {
      const details = event.target.closest('details')
      if (details) details.open = true
    }}>
    <div className="expense-heading">
      <div>
        <small>{expense ? 'Edit expense' : 'New expense'}</small>
        <h2 id="expense-title">{expense ? 'Edit expense' : 'Add an expense'}</h2>
        <p>{expense ? 'New amounts and schedules apply only to newly generated payments.'
          : 'Plan a payment and choose how often it repeats.'}</p>
      </div>
      <Button aria-label="Close" disabled={saving} onClick={close}><X /></Button>
    </div>
    <fieldset disabled={saving} className="expense-body">
      <Input label="Expense name" id="expense-name" name="name" icon={ReceiptText} required
        defaultValue={expense?.name} maxLength={150} pattern=".*\S.*" title="Enter an expense name" placeholder="e.g. Internet bill" />
      <div className="expense-grid">
        <Input label="Amount (CAD)" id="amount" name="default_amount" icon={DollarSign}
          defaultValue={expense?.default_amount} inputMode="decimal" pattern="(?=.*[1-9])[0-9]{1,8}([.][0-9]{1,2})?"
          title="Enter a positive amount with up to eight digits and two decimal places" placeholder="0.00" required />
        {check ? <Select label={recurring ? 'Start from paycheck' : 'Paycheck'} name="paycheck" required
          value={String(check.id)} onValueChange={id => setCheck(checks.find(item => String(item.id) === id))}
          options={checks.map(item => ({
            value: String(item.id),
            label: `Group ${item.group} · ${payday(item.pay_date)}`,
          }))} />
          : recurring && frequency === 'per_paycheck'
            ? <label>Paycheck groups<input className="group-summary" readOnly value="Both groups" /></label>
            : <Select label="Preferred group" name="default_group" options={groups}
              value={group} onValueChange={setGroup} required />}
      </div>
      <Select label="Category (optional)" name="category" defaultValue={expense?.category ?? 'Other'}
        options={categories.map(category => ({ value: category, label: category }))} />
      <ExpenseSchedule expense={expense} recurring={recurring} setRecurring={setRecurring}
        frequency={frequency} setFrequency={setFrequency} payDate={check?.pay_date} />
    </fieldset>
    <div className="expense-actions">
      {error && <p role="alert">{error}</p>}
      {expense && <Button className="archive" disabled={saving} onClick={archive}><Archive />Archive</Button>}
      <Button disabled={saving} onClick={close}>Cancel</Button>
      <Button type="submit" disabled={saving}>
        {!expense && <Plus />}{saving ? 'Saving…' : expense ? 'Save Changes' : 'Add Expense'}
      </Button>
    </div>
  </form>
}

export default function ExpenseModal({ checks, expense, onSaved, busy }) {
  const dialog = useRef(null)
  const [open, setOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const eligible = checks?.filter(check => check.status === 'upcoming')

  useLayoutEffect(() => {
    if (open) {
      dialog.current.showModal()
      dialog.current.querySelector('#expense-name').focus()
    }
  }, [open])

  return <>
    {expense ? <Button aria-label={`Edit ${expense.name}`} onClick={() => setOpen(true)}><Pencil /></Button>
      : <Button className="primary" disabled={eligible?.length === 0 || busy} onClick={() => setOpen(true)}>
          <Plus />Add Expense
        </Button>}
    {open && <dialog ref={dialog} className="expense-modal" aria-labelledby="expense-title"
      onCancel={event => { if (saving) event.preventDefault() }} onClose={() => setOpen(false)}>
      <ExpenseForm checks={eligible ?? []} expense={expense} close={() => dialog.current.close()}
        onSaved={onSaved} saving={saving} setSaving={setSaving} />
    </dialog>}
  </>
}
