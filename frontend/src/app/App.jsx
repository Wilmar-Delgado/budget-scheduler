import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import AuthProvider from '../context/AuthProvider'
import Login from '../features/auth/Login'
import Layout from '../components/layout/Layout'
import Dashboard from '../features/dashboard/Dashboard'
import Expenses from '../features/expenses/Expenses'
import PaycheckHistory from '../features/paychecks/PaycheckHistory'
import { Settings } from '../pages/Workspace'
import '../styles/layout.css'

export default function App() {
  return <BrowserRouter>
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="expenses" element={<Expenses />} />
          <Route path="paychecks" element={<PaycheckHistory />} />
          <Route path="settings" element={<Settings />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AuthProvider>
  </BrowserRouter>
}
