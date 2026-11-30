import clsx, { type ClassValue } from "clsx";
import { format, fromUnixTime } from "date-fns";
import { getAddress, isAddress } from "viem";

export function cn(...inputs: ClassValue[]) {
  return clsx(inputs);
}

export function parseTimestamp(value: string | number | Date | null | undefined): Date | null {
  if (value === null || value === undefined) {
    return null;
  }
  if (value instanceof Date) {
    return value;
  }
  if (typeof value === "number") {
    return fromUnixTime(value);
  }
  if (/^\d+$/.test(value)) {
    return fromUnixTime(Number(value));
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDateTime(value: string | number | Date | null | undefined): string {
  const date = parseTimestamp(value);
  return date ? format(date, "MMM dd, yyyy HH:mm:ss") : "—";
}

export function formatCompactDateTime(value: string | number | Date | null | undefined): string {
  const date = parseTimestamp(value);
  return date ? format(date, "MMM d HH:mm") : "—";
}

export function formatCompactRelativeTime(value: string | number | Date | null | undefined): string {
  const date = parseTimestamp(value);
  if (!date) return "—";

  const deltaMs = Date.now() - date.getTime();
  const absMs = Math.abs(deltaMs);

  if (absMs < 60_000) {
    return "now";
  }

  const minuteMs = 60_000;
  const hourMs = 60 * minuteMs;
  const dayMs = 24 * hourMs;
  const weekMs = 7 * dayMs;
  const monthMs = 30 * dayMs;
  const yearMs = 365 * dayMs;

  const formatUnit = (ms: number, suffix: string) => `${Math.floor(absMs / ms)}${suffix}`;

  if (absMs < hourMs) return formatUnit(minuteMs, "m");
  if (absMs < dayMs) return formatUnit(hourMs, "h");
  if (absMs < weekMs) return formatUnit(dayMs, "d");
  if (absMs < monthMs) return formatUnit(weekMs, "w");
  if (absMs < yearMs) return formatUnit(monthMs, "mo");
  return formatUnit(yearMs, "y");
}

const DECIMAL_PATTERN = /^-?\d+(\.\d+)?$/;

/**
 * Group an exact decimal string without going through float64. The API sends
 * amounts as exact decimal strings, and Number() would silently round anything
 * past ~17 significant digits -- which an 18-decimal token amount exceeds.
 */
function formatExactDecimal(value: string, maximumFractionDigits: number): string | null {
  const trimmed = value.trim();
  if (!DECIMAL_PATTERN.test(trimmed)) {
    return null;
  }
  const negative = trimmed.startsWith("-");
  const [whole, fraction = ""] = (negative ? trimmed.slice(1) : trimmed).split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const kept = fraction.slice(0, maximumFractionDigits).replace(/0+$/, "");
  const sign = negative && /[1-9]/.test(whole + fraction) ? "-" : "";
  return `${sign}${grouped}${kept ? `.${kept}` : ""}`;
}

export function formatAmount(value: string | number | null | undefined, maximumFractionDigits = 4): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }

  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return String(value);
  }

  const abs = Math.abs(numeric);
  if (abs >= 1_000_000_000) return `${(numeric / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `${(numeric / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `${(numeric / 1_000).toFixed(2)}K`;

  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits,
  }).format(numeric);
}

export function formatFullAmount(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  if (typeof value === "string") {
    const exact = formatExactDecimal(value, 18);
    if (exact !== null) {
      return exact;
    }
  }
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return String(value);
  }
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 18,
  }).format(numeric);
}

export function formatPrice(value: string | number | null | undefined, maximumFractionDigits = 6): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }

  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return String(value);
  }

  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits,
  }).format(numeric);
}

/**
 * A price to a fixed number of significant digits, so a figure that changes
 * magnitude keeps a steady width: 146.484, 85.2477, 0.00602631.
 */
export function formatPriceSignificant(value: string | number | null | undefined, digits = 6): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }

  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return String(value);
  }

  return new Intl.NumberFormat("en-US", { maximumSignificantDigits: digits }).format(numeric);
}

export function formatUsd(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }

  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return String(value);
  }

  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: Math.abs(numeric) >= 100 ? 0 : 2,
    maximumFractionDigits: Math.abs(numeric) >= 100 ? 0 : 2,
  }).format(numeric);
}

export function formatMiddleEllipsis(
  value: string | null | undefined,
  leading = 6,
  trailing = 4,
): string {
  if (!value) return "—";
  if (trailing <= 0) {
    return value.length <= leading ? value : `${value.slice(0, leading)}…`;
  }
  if (value.length <= leading + trailing + 1) {
    return value;
  }
  return `${value.slice(0, leading)}…${value.slice(-trailing)}`;
}

export function formatAddress(
  value: string | null | undefined,
  width = 6,
  tailWidth = 4,
): string {
  if (!value) return "—";
  const display = isAddress(value) ? getAddress(value) : value;
  return formatMiddleEllipsis(display, width, tailWidth);
}

export function formatHash(value: string | null | undefined, width = 8): string {
  if (!value) return "—";
  return formatMiddleEllipsis(value, width, 4);
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds)) {
    return "—";
  }

  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ${minutes % 60}m`;
  const days = Math.floor(hours / 24);
  return `${days}d ${hours % 24}h`;
}

export type KickedDisplayMode = "relative" | "absolute";

export function toggleKickedDisplayMode(current: KickedDisplayMode): KickedDisplayMode {
  return current === "relative" ? "absolute" : "relative";
}

export function renderKickedValue(value: string, mode: KickedDisplayMode): string {
  if (mode !== "relative") {
    return formatCompactDateTime(value);
  }
  const relative = formatCompactRelativeTime(value);
  if (relative === "now" || relative === "—") return relative;
  // A window that has not opened yet reads forward.
  const date = parseTimestamp(value);
  return date && date.getTime() > Date.now() ? `in ${relative}` : `${relative} ago`;
}

export function formatUnsignedPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(Math.abs(value))}%`;
}

export function formatSignedUsdDelta(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) {
    return "—";
  }
  const numeric = Number(value);
  if (numeric > 0) return `+${formatUsd(Math.abs(numeric))}`;
  if (numeric < 0) return `−${formatUsd(Math.abs(numeric))}`;
  return formatUsd(0);
}

export function signedMetricTone(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "text-tertiary";
  }
  if (value > 0) return "text-positive";
  if (value < 0) return "text-negative";
  return "text-primary";
}

/**
 * Money at three significant digits, keeping zeros so a column reads evenly:
 * $23.4M, $6.70M, $161K, $22.8. The exact value belongs in a title or a drawer.
 */
export function formatCompactUsd(value: string | number | null | undefined, { signed = false } = {}): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return String(value);
  }
  const abs = Math.abs(numeric);
  const sign = numeric < 0 ? "−" : signed && numeric > 0 ? "+" : "";
  if (abs > 0 && abs < 1) {
    return `${sign}$${abs.toFixed(2)}`;
  }
  const units: Array<[number, string]> = [[1e9, "B"], [1e6, "M"], [1e3, "K"]];
  for (const [size, suffix] of units) {
    if (abs >= size) {
      const scaled = abs / size;
      const digits = scaled >= 100 ? 0 : scaled >= 10 ? 1 : 2;
      return `${sign}$${scaled.toFixed(digits)}${suffix}`;
    }
  }
  const digits = abs >= 100 ? 0 : abs >= 10 ? 1 : 2;
  return `${sign}$${abs.toFixed(digits)}`;
}

/** A signed percent with a true minus sign, so direction never rests on colour alone. */
export function formatSignedPercent(value: number | null | undefined, maximumFractionDigits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  const formatted = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits,
  }).format(Math.abs(value));
  if (value > 0) return `+${formatted}%`;
  if (value < 0) return `−${formatted}%`;
  return `${formatted}%`;
}

export function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return value.toLocaleString("en-US");
}

export function coerceFiniteNumber(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}
