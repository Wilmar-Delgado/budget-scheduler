import { api } from './client'

export async function currentUser(signal) {
  const { data } = await api.get('auth/me/', { signal })
  return data
}

export async function login(credentials) {
  await api.get('auth/csrf/')
  const { data } = await api.post('auth/login/', credentials)
  return data
}

export async function logout() {
  await api.get('auth/csrf/')
  await api.post('auth/logout/')
}
