import { api, write } from './client'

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

export function generatePaychecks() {
  return write('post', 'paychecks/generate/')
}
