import { api } from './client'

export async function getHistory(page, period, signal) {
  const { data } = await api.get('paychecks/history/', { params: { page, period }, signal })
  return data
}

export async function getPaycheck(id, signal) {
  const { data } = await api.get(`paychecks/${id}/`, { signal })
  return data
}
