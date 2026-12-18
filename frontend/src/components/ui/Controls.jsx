import { LoaderCircle, Wallet } from 'lucide-react'

export function Brand() {
  return <div className="brand"><span><Wallet aria-hidden="true" /></span>Budget Scheduler</div>
}

export function Button({ type = 'button', ...props }) {
  return <button type={type} {...props} />
}

export function Input({ label, icon: Icon, children, ...props }) {
  return <div className="field">
    <label htmlFor={props.id}>{label}</label>
    <div className="control"><Icon size={18} aria-hidden="true" /><input {...props} />{children}</div>
  </div>
}

export function LoadingState({ children = "Checking session…" }) {
  return <div className="center" role="status"><LoaderCircle className="spin" />{children}</div>
}

export function Card({ children, className = '' }) {
  return <section className={'card ' + className}>{children}</section>
}

export function PageHeader({ title, children }) {
  return <header><h1>{title}</h1><p>{children}</p></header>
}

export function EmptyState({ icon: Icon, title, children }) {
  return <Card className="empty"><Icon size={32} /><h2>{title}</h2><p>{children}</p></Card>
}
