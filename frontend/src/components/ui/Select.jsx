import { useId } from 'react'
import * as Radix from '@radix-ui/react-select'
import { Check, ChevronDown } from 'lucide-react'
import './select.css'

export default function Select({ label, options, ...props }) {
  const id = useId()
  return <div className="select-field">
    <label htmlFor={id}>{label}</label>
    <Radix.Root {...props}>
      <Radix.Trigger id={id} className="select-trigger">
        <Radix.Value />
        <Radix.Icon asChild><ChevronDown /></Radix.Icon>
      </Radix.Trigger>
      {/* Keep the fixed popup inside the native dialog's focus boundary. */}
      <Radix.Content className="select-menu" position="popper" sideOffset={4} collisionPadding={8}>
        <Radix.Viewport>
          {options.map(({ value, label }) =>
            <Radix.Item key={value} value={value} className="select-option">
              <Radix.ItemText>{label}</Radix.ItemText>
              <Radix.ItemIndicator><Check size={16} /></Radix.ItemIndicator>
            </Radix.Item>
          )}
        </Radix.Viewport>
      </Radix.Content>
    </Radix.Root>
  </div>
}
