import { api } from './client'

export async function getDashboard(offset, signal) {
  const { data } = await api.get('dashboard/', { params: { offset }, signal })
  // Occurrences expose temporary status, but recurring is an independent flag.
  const recurringIds = new Set()
  if (data.paychecks.some(check => check.occurrences.length)) {
    const response = await api.get('expenses/', { params: { characteristic: 'recurring' }, signal })
    for (const expense of response.data) recurringIds.add(expense.id)
  }
  return { ...data, recurringIds }
}

async function post(path, payload) {
  await api.get('auth/csrf/')
  await api.post(path, payload)
}

export function generatePaychecks() {
  return post('paychecks/generate/')
}

export function addExpense(paycheck, fields) {
  // A specific paycheck bypasses Django's recurrence scheduler.
  const allocation = fields.is_recurring
    ? { next_due_date: fields.next_due_date || paycheck.pay_date }
    : { paycheck: paycheck.id, frequency: 'once' }
  return post('expenses/', { ...fields, default_group: paycheck.group, ...allocation })
}
