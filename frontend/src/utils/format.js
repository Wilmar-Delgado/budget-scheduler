const cad = new Intl.NumberFormat('en-CA', { style: 'currency', currency: 'CAD' })
const date = new Intl.DateTimeFormat('en-CA', {
  month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
})

export const money = value => cad.format(value)
export const payday = value => date.format(new Date(value + 'T00:00:00Z'))
