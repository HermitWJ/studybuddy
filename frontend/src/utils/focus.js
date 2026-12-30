export const maxMinutes = 180

export function focusLength(input, fallback = 25) {
  const value = Number(input)
  return Number.isInteger(value) && value > 0 && value <= maxMinutes ? value : fallback
}
