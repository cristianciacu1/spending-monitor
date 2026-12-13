import type { CurrencyCode, IsoDate, IsoMonth } from '../types/api';

const currencyFormatterCache = new Map<string, Intl.NumberFormat>();

function getCurrencyFormatter(
  currency: CurrencyCode,
  showDecimals: boolean,
): Intl.NumberFormat {
  const code = currency.toUpperCase();
  const key = `${code}:${showDecimals ? '2' : '0'}`;
  const cached = currencyFormatterCache.get(key);
  if (cached) return cached;

  const formatter = new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: code,
    minimumFractionDigits: showDecimals ? 2 : 0,
    maximumFractionDigits: showDecimals ? 2 : 0,
  });
  currencyFormatterCache.set(key, formatter);
  return formatter;
}

export function formatCurrency(
  amount: number,
  currency: CurrencyCode = 'EUR',
  options?: { showDecimals?: boolean },
): string {
  const showDecimals = options?.showDecimals ?? true;
  try {
    return getCurrencyFormatter(currency, showDecimals).format(amount);
  } catch {
    const formatted = amount.toLocaleString('en-US', {
      minimumFractionDigits: showDecimals ? 2 : 0,
      maximumFractionDigits: showDecimals ? 2 : 0,
    });
    return `${currency} ${formatted}`;
  }
}

export function formatSignedCurrency(
  amount: number,
  currency: CurrencyCode = 'EUR',
  options?: { showDecimals?: boolean },
): string {
  if (amount > 0) {
    return `+${formatCurrency(amount, currency, options)}`;
  }
  if (amount < 0) {
    return `-${formatCurrency(Math.abs(amount), currency, options)}`;
  }
  return formatCurrency(0, currency, options);
}

const isoDateFormatter = new Intl.DateTimeFormat('en-US', {
  month: 'short',
  day: 'numeric',
  timeZone: 'UTC',
});

const isoMonthFormatter = new Intl.DateTimeFormat('en-US', {
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
});

const isoMonthShortFormatter = new Intl.DateTimeFormat('en-US', {
  month: 'long',
  timeZone: 'UTC',
});

/**
 * Formats an ISO date ("YYYY-MM-DD") to e.g. "Dec 11" using UTC
 * so local timezones never cause off-by-one day shifts.
 */
export function formatIsoDate(isoDate: IsoDate): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  if (!match) return isoDate;

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (Number.isNaN(date.getTime())) return isoDate;

  return isoDateFormatter.format(date);
}

/**
 * Formats an ISO month ("YYYY-MM") to e.g. "December 2026".
 */
export function formatIsoMonth(isoMonth: IsoMonth): string {
  const match = /^(\d{4})-(\d{2})$/.exec(isoMonth.trim());
  if (!match) return isoMonth;

  const year = Number(match[1]);
  const month = Number(match[2]);
  const date = new Date(Date.UTC(year, month - 1, 1));
  if (Number.isNaN(date.getTime())) return isoMonth;

  return isoMonthFormatter.format(date);
}

/**
 * Formats an ISO month ("YYYY-MM") to e.g. "December".
 */
export function formatIsoMonthShort(isoMonth: IsoMonth): string {
  const match = /^(\d{4})-(\d{2})$/.exec(isoMonth.trim());
  if (!match) return isoMonth;

  const year = Number(match[1]);
  const month = Number(match[2]);
  const date = new Date(Date.UTC(year, month - 1, 1));
  if (Number.isNaN(date.getTime())) return isoMonth;

  return isoMonthShortFormatter.format(date);
}
