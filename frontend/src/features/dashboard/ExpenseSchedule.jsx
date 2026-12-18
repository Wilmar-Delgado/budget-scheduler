import { useState } from 'react'
import { ChevronDown, Repeat2, SlidersHorizontal, Shuffle } from 'lucide-react'
import Select from '../../components/ui/Select'

const frequencies = [
  { value: 'monthly', label: 'Monthly' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'biweekly', label: 'Every two weeks' },
  { value: 'per_paycheck', label: 'Every paycheck' },
]

function Characteristic({ icon: Icon, name, title, children, onChange }) {
  return <label className="characteristic">
    <Icon size={17} />
    <span>{title}<small>{children}</small></span>
    <input type="checkbox" role="switch" name={name} onChange={onChange} />
  </label>
}

export default function ExpenseSchedule({ recurring, setRecurring, payDate }) {
  const [frequency, setFrequency] = useState('monthly')
  const [due, setDue] = useState('')
  const everyPaycheck = recurring && frequency === 'per_paycheck'

  return <>
    <div className="characteristics" role="group" aria-label="Expense characteristics">
      <Characteristic icon={Repeat2} name="is_recurring" title="Recurring expense"
        onChange={event => setRecurring(event.target.checked)}>
        {recurring ? 'Repeats on the schedule below.' : 'Set a frequency and optional payment limit.'}
      </Characteristic>
      <Characteristic icon={SlidersHorizontal} name="is_variable" title="Variable amount">
        Allow amounts to vary by payment.
      </Characteristic>
      <Characteristic icon={Shuffle} name="is_flexible" title="Flexible allocation">
        Mark this expense as movable between paychecks.
      </Characteristic>
    </div>
    <details className="schedule" open={recurring}>
      <summary>Advanced scheduling <ChevronDown size={17} /></summary>
      <div className="expense-grid">
        {recurring && <Select label="Frequency" name="frequency" options={frequencies}
          value={frequency} onValueChange={setFrequency} />}
        {recurring && <label>End date (optional)
          <input type="date" name="end_date" min={everyPaycheck ? payDate : due || payDate} max="9999-12-31" />
        </label>}
        {!everyPaycheck && <label>Next due date
          <input type="date" name="next_due_date" min={recurring ? payDate : undefined}
            max="9999-12-31" value={due} onChange={event => setDue(event.target.value)} />
        </label>}
        {recurring && <label>Payments remaining
          <input type="number" name="remaining_payments" min="1" max="2147483647" step="1" placeholder="No limit" />
        </label>}
        <label className="expense-notes">Notes (optional)
          <textarea name="notes" rows={2} placeholder="Optional details about this expense..." />
        </label>
      </div>
      {recurring && <small>{everyPaycheck
        ? 'Payments start on the selected payday and repeat on each payday.'
        : 'Defaults to the selected payday. Each payment uses the latest eligible paycheck on or before its due date.'}</small>}
    </details>
  </>
}
