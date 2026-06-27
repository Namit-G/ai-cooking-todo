/**
 * Utility functions for currency conversions.
 * Every monetary value is represented as an integer in paise (1 INR = 100 paise)
 * to avoid floating-point math errors.
 */

/**
 * Formats a raw paise integer value to standard INR display string format (e.g. ₹125.50).
 *
 * @param paise The value in paise (integer)
 * @returns Formatted currency string
 */
export function formatPaise(paise: number): string {
  if (isNaN(paise) || paise === null || paise === undefined) {
    return "₹0.00";
  }

  const isNegative = paise < 0;
  const absolutePaise = Math.abs(paise);
  const rupees = Math.floor(absolutePaise / 100);
  const cents = absolutePaise % 100;
  const centsStr = cents.toString().padStart(2, "0");

  return `${isNegative ? "-" : ""}₹${rupees}.${centsStr}`;
}

/**
 * Parses a rupee decimal string (e.g. "125.50" or "100") into a raw paise integer.
 *
 * @param rupees The string containing currency value
 * @returns Integer value in paise
 */
export function parseToPaise(rupees: string): number {
  if (!rupees) {
    return 0;
  }

  // Remove any currency symbol or commas
  const cleaned = rupees.replace(/[₹$,]/g, "").trim();
  const val = parseFloat(cleaned);
  if (isNaN(val)) {
    return 0;
  }

  // Multiply by 100 and round to nearest integer to eliminate floating point issues
  return Math.round(val * 100);
}
