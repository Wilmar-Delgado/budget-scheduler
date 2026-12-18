import { useState } from 'react'
import { ChevronDown, Repeat2, SlidersHorizontal, Shuffle } from 'lucide-react'
import Select from '../../components/ui/Select'
import { frequencies } from './options'

function Characteristic({ icon: Icon, name, title, children, defaultChecked, onChange }) {
  return <label className="characteristic">
    <Icon size={17} />
    <span>{title}<small>{children}</small></span>
    <input type="checkbox" role="switch" name={name} defaultChecked={defaultChecked} onChange={onChange} />
  </label>
}

export default function ExpenseSchedule({ recurring, setRecurring, frequency, setFrequency, payDate, expense }) {
  const [due, setDue] = useState(expense?.next_due_date ?? '')
  const everyPaycheck = recurring && frequency === 'per_paycheck'

  return <>
    <div className="characteristics" role="group" aria-label="Expense characteristics">
      <Characteristic icon={Repeat2} name="is_recurring" defaultChecked={expense?.is_recurring} title="Recurring expense"
        onChange={event => setRecurring(event.target.checked)}>
        {recurring ? 'Repeats on the schedule below.' : 'Set a frequency and optional payment limit.'}
      </Characteristic>
      <Characteristic icon={SlidersHorizontal} name="is_variable" defaultChecked={expense?.is_variable} title="Variable amount">
        Allow amounts to vary by payment.
      </Characteristic>
      <Characteristic icon={Shuffle} name="is_flexible" defaultChecked={expense?.is_flexible} title="Flexible allocation">
        Mark this expense as movable between paychecks.
      </Characteristic>
    </div>
    <details className="schedule" open={recurring}>
      <summary>Advanced scheduling <ChevronDown size={17} /></summary>
      <div className="expense-grid">
        {recurring && <Select label="Frequency" name="frequency" options={frequencies}
          value={frequency} onValueChange={setFrequency} />}
        {recurring && <label>End date (optional)
          <input type="date" name="end_date" defaultValue={expense?.end_date ?? ''} min={due || payDate} max="9999-12-31" />
        </label>}
        <label>{recurring ? 'Next due date' : 'Due date'}
          <input type="date" name="next_due_date" min={recurring ? payDate : undefined}
            max="9999-12-31" value={due} onChange={event => setDue(event.target.value)} />
        </label>
        {recurring && <label>Payments remaining
          <input type="number" name="remaining_payments" defaultValue={expense?.remaining_payments ?? ''} min="1" max="2147483647" step="1" placeholder="No limit" />
        </label>}
        <label className="expense-notes">Notes (optional)
          <textarea name="notes" defaultValue={expense?.notes} rows={2} placeholder="Optional details about this expense..." />
        </label>
      </div>
      {recurring && <small>
        {everyPaycheck
          ? 'The full amount applies to each payday in both groups, starting on or after the next due date.'
          : frequency === 'biweekly'
            ? 'Biweekly repeats every 14 days. Choose Every paycheck to cover both groups on each payday.'
            : 'Each payment uses the latest eligible paycheck on or before its due date.'}
        {payDate ? ' A blank date defaults to the selected payday.'
          : !everyPaycheck && ' The preferred group starts an undated schedule.'}
        {' '}The limit includes existing non-skipped payments. Leave blank for no limit.
      </small>}
    </details>
  </>
}
