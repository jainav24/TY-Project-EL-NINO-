/**
 * Statistical and Indian currency formatting helpers.
 * Formats numbers strictly using Indian digit grouping (lakh, crore).
 */

export function formatINR(val: number): string {
  if (isNaN(val)) return '₹0';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(val);
}

export function formatCurrencyPaisa(val: number): string {
  if (isNaN(val)) return '₹0.00';
  return `₹${val.toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatCrore(valCrore: number, decimals: number = 2): string {
  if (isNaN(valCrore)) return '₹0.00 Cr';
  return `₹${valCrore.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })} Cr`;
}

export function formatLakh(valLakh: number, decimals: number = 2): string {
  if (isNaN(valLakh)) return '₹0.00 L';
  return `₹${valLakh.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })} L`;
}

export function formatPercent(valPct: number, decimals: number = 1): string {
  if (isNaN(valPct)) return '0.0%';
  return `${valPct.toFixed(decimals)}%`;
}

export function formatRatio(val: number, decimals: number = 2): string {
  if (isNaN(val)) return '1.00x';
  return `${val.toFixed(decimals)}x`;
}

export function formatNumber(val: number, decimals: number = 0): string {
  if (isNaN(val)) return '0';
  return val.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}
