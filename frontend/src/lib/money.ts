/**
 * Integer-paise formatting and parsing using the Indian numbering system.
 * Matches backend/app/money.py.
 */

const MINUS = "−";

function indianGroup(digits: string): string {
  if (digits.length <= 3) return digits;
  const lastThree = digits.slice(-3);
  let rest = digits.slice(0, -3);
  const groups: string[] = [];
  while (rest.length > 2) {
    groups.push(rest.slice(-2));
    rest = rest.slice(0, -2);
  }
  if (rest.length > 0) groups.push(rest);
  groups.reverse();
  return `${groups.join(",")},${lastThree}`;
}

export function formatINR(
  paise: number,
  options?: { showPaise?: boolean; showPlus?: boolean }
): string {
  const showPaise = options?.showPaise ?? false;
  const showPlus = options?.showPlus ?? false;
  const negative = paise < 0;
  const absPaise = Math.abs(Math.trunc(paise));

  let body: string;
  if (showPaise) {
    const rupees = Math.floor(absPaise / 100);
    const rem = absPaise % 100;
    body = `${indianGroup(String(rupees))}.${String(rem).padStart(2, "0")}`;
  } else {
    const roundedRupees = Math.floor((absPaise + 50) / 100);
    body = indianGroup(String(roundedRupees));
  }

  if (negative) return `${MINUS}₹${body}`;
  if (showPlus && paise > 0) return `+₹${body}`;
  return `₹${body}`;
}

export function rupeesInputToPaise(input: string): number | null {
  const cleaned = input.replace(/[₹,\s]/g, "").replace(/−/g, "-").trim();
  if (!cleaned || !/^-?\d+(?:\.\d{1,2})?$/.test(cleaned)) return null;
  const neg = cleaned.startsWith("-");
  const unsigned = neg ? cleaned.slice(1) : cleaned;
  const [rupeesPart, paisePart = ""] = unsigned.split(".");
  const rupees = Number.parseInt(rupeesPart, 10);
  const paise = Number.parseInt(paisePart.padEnd(2, "0"), 10);
  const total = rupees * 100 + paise;
  return neg ? -total : total;
}

export function paiseToRupeesInput(paise: number): string {
  const neg = paise < 0;
  const abs = Math.abs(Math.trunc(paise));
  const r = Math.floor(abs / 100);
  const p = abs % 100;
  const body = p === 0 ? String(r) : `${r}.${String(p).padStart(2, "0")}`;
  return neg ? `-${body}` : body;
}
