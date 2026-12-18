export const frequencies = [
  { value: 'monthly', label: 'Monthly' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'biweekly', label: 'Biweekly' },
  { value: 'per_paycheck', label: 'Every paycheck' },
]

export const groups = ['A', 'B'].map(group => ({ value: group, label: 'Group ' + group }))

export const characteristics = [
  { value: 'is_recurring', label: 'Recurring' },
  { value: 'is_temporary', label: 'Temporary' },
  { value: 'is_variable', label: 'Variable' },
  { value: 'is_flexible', label: 'Flexible' },
]
