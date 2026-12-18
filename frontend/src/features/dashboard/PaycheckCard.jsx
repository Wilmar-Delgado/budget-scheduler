import { CalendarDays, ReceiptText } from 'lucide-react'
import { Card } from '../../components/ui/Controls'
import { money, payday } from '../../utils/format'

export function PaycheckStatusBadge({ status, children }) {
  return <span className={'badge ' + status}>{children ?? status}</span>
}

function ExpenseRow({ item, recurring }) {
  const traits = [
    recurring && 'Recurring',
    item.is_temporary && 'Temporary',
    item.is_variable && 'Variable',
    item.is_flexible && 'Flexible',
  ].filter(Boolean)

  return <li className="row">
    <div>
      <strong>{item.expense_name}</strong>
      <small>{item.category || 'Uncategorized'}</small>
      {traits.length > 0 && <small className="traits">{traits.join(' · ')}</small>}
    </div>
    <div className="payment">
      <strong>{money(item.amount)}</strong>
      <small className={item.status}>{item.status}</small>
    </div>
  </li>
}

export default function PaycheckCard({ check, recurringIds, statusLabel }) {
  return <Card className="paycheck">
    <div className="pay-head">
      <div className="row">
        <span className="group">Group {check.group}</span>
        <PaycheckStatusBadge status={check.display_status}>{statusLabel}</PaycheckStatusBadge>
      </div>
      <h2><CalendarDays size={19} />{payday(check.pay_date)}</h2>
      <div className="row income">Net paycheck <strong>{money(check.net_amount)}</strong></div>
    </div>
    <div className="assigned">
      <h3>Assigned expenses <span>{check.item_count}</span></h3>
      {check.occurrences.length
        ? <ul>{check.occurrences.map(item =>
            <ExpenseRow key={item.id} item={item} recurring={recurringIds?.has(item.expense)} />
          )}</ul>
        : <p className="unassigned"><ReceiptText />No assigned expenses</p>}
    </div>
    <div className="totals">
      <div className="row">Planned expenses <strong>{money(check.planned_total)}</strong></div>
      <div className="row">Paid <strong>{money(check.paid_total)}</strong></div>
      <div className="row available">Remaining available
        <strong className={String(check.remaining_available).startsWith('-') ? 'negative' : ''}>
          {money(check.remaining_available)}
        </strong>
      </div>
    </div>
  </Card>
}
