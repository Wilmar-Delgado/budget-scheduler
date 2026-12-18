import axios from 'axios'

export const api = axios.create({
  baseURL: '/api/',
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
  timeout: 15000,
})

export function errorMessage(error) {
  const { status, data } = error.response ?? {}
  if (!status || status >= 500) return 'Could not reach Budget Scheduler. Please try again.'
  if (status === 403) return 'Request denied. Refresh the page and try again.'
  if (status === 401) return 'Your session has expired. Please sign in again.'
  if (data && typeof data === 'object') {
    const messages = Object.entries(data).map(([key, value]) =>
      ['detail', 'non_field_errors'].includes(key) ? String(value) : key + ': ' + value
    )
    if (messages.length) return messages.join(' ')
  }
  return 'Request failed. Please try again.'
}

export async function write(method, url, data) {
  await api.get('auth/csrf/')
  const response = await api.request({ method, url, data })
  return response.data
}
