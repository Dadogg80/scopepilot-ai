/** One way to write amounts: whole units for headlines, two decimals where the exact figure matters. */
export function money(value: number | string, currency: string | null = "EUR", digits = 0): string {
  const number = Number(value).toLocaleString("en", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return `${currency ?? "EUR"} ${number}`;
}

/** A short date and time that tells two runs for the same customer apart. */
export function shortDate(iso: string): string {
  return new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
