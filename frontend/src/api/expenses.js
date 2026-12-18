import { api, write } from './client'

export async function listExpenses(signal) {
  const { data } = await api.get('expenses/', { signal })
  return data
}

export function createExpense(fields, paycheck) {
  // A specific paycheck bypasses the scheduler. Only pin one-time payments.
  if (!paycheck) return write('post', 'expenses/', fields)
  const allocation = fields.is_recurring
    ? { next_due_date: fields.next_due_date || paycheck.pay_date }
    : { paycheck: paycheck.id }
  return write('post', 'expenses/', { ...fields, default_group: paycheck.group, ...allocation })
}

export function updateExpense(id, fields) {
  return write('patch', `expenses/${id}/`, fields)
}

export function archiveExpense(id) {
  return write('post', `expenses/${id}/archive/`)
}
