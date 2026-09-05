const BENGALI_DIGITS = ['০', '১', '২', '৩', '৪', '৫', '৬', '৭', '৮', '৯']

function toBengaliDigits(value: string): string {
  return value.replace(/[0-9]/g, (d) => BENGALI_DIGITS[Number(d)])
}

/** Western digits by default; Bengali digits only when the caller opts in
 * (CLAUDE.md §10 — reports/PDFs always stay Western regardless of this). */
export function formatNumber(value: number | string, useBengaliNumerals = false): string {
  const str = typeof value === 'number' ? String(value) : value
  return useBengaliNumerals ? toBengaliDigits(str) : str
}

function groupSouthAsian(integerDigits: string): string {
  const negative = integerDigits.startsWith('-')
  const digits = negative ? integerDigits.slice(1) : integerDigits
  const lastThree = digits.slice(-3)
  const rest = digits.slice(0, -3)
  const groupedRest = rest ? rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',') : ''
  const grouped = groupedRest ? `${groupedRest},${lastThree}` : lastThree
  return negative ? `-${grouped}` : grouped
}

/** South Asian lakh/crore grouping: ৳ 8,45,000 — not ৳ 845,000. */
export function formatMoney(value: number, useBengaliNumerals = false): string {
  const negative = value < 0
  const grouped = groupSouthAsian(String(Math.round(Math.abs(value))))
  const signed = negative ? `-${grouped}` : grouped
  return `৳ ${useBengaliNumerals ? toBengaliDigits(signed) : signed}`
}
