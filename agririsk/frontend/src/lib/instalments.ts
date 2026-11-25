/**
 * Client-side amortisation calculator matching backend/pricing/instalments.py.
 * Exact down to the paisa.
 */

export interface ScheduleRow {
  instalment_no: number;
  due_month: string;
  opening_balance_inr: number;
  amount_inr: number;
  amount_lakh: number;
  principal_inr: number;
  interest_inr: number;
  closing_balance_inr: number;
  status: string;
}

export interface AmortisationResult {
  schedule: ScheduleRow[];
  total_principal_inr: number;
  total_interest_inr: number;
  total_payments_inr: number;
}

export function computeAmortisation(
  principalInr: number,
  annualRatePct: number,
  nInstalments: number
): AmortisationResult {
  if (nInstalments <= 0) nInstalments = 1;
  const P = Math.round(principalInr * 100) / 100;
  if (P <= 0) {
    return {
      schedule: [],
      total_principal_inr: 0,
      total_interest_inr: 0,
      total_payments_inr: 0,
    };
  }

  // 0% rate case
  if (annualRatePct <= 0) {
    const baseAmount = Math.floor((P / nInstalments) * 100) / 100;
    let balance = P;
    const schedule: ScheduleRow[] = [];
    let totPrincipal = 0;

    for (let i = 1; i <= nInstalments; i++) {
      const openBal = balance;
      let pmt = baseAmount;
      if (i === nInstalments) {
        pmt = Math.round(balance * 100) / 100;
      }
      balance = Math.max(0, Math.round((balance - pmt) * 100) / 100);
      totPrincipal += pmt;

      schedule.push({
        instalment_no: i,
        due_month: `Month ${i}`,
        opening_balance_inr: openBal,
        amount_inr: pmt,
        amount_lakh: pmt / 100000,
        principal_inr: pmt,
        interest_inr: 0,
        closing_balance_inr: balance,
        status: i === 1 ? 'Due Month 1' : 'Scheduled',
      });
    }

    return {
      schedule,
      total_principal_inr: Math.round(totPrincipal * 100) / 100,
      total_interest_inr: 0,
      total_payments_inr: Math.round(totPrincipal * 100) / 100,
    };
  }

  // R > 0 case
  const monthlyRate = annualRatePct / (12 * 100);
  const annuityFactor =
    monthlyRate / (1 - Math.pow(1 + monthlyRate, -nInstalments));
  const rawPayment = P * annuityFactor;
  const scheduledPmt = Math.round(rawPayment * 100) / 100;

  let balance = P;
  let totInterest = 0;
  let totPrincipal = 0;
  const schedule: ScheduleRow[] = [];

  for (let i = 1; i <= nInstalments; i++) {
    const openBal = balance;
    let interest = Math.round(openBal * monthlyRate * 100) / 100;
    let principal = Math.round((scheduledPmt - interest) * 100) / 100;
    let pmt = scheduledPmt;

    if (i === nInstalments) {
      principal = openBal;
      pmt = Math.round((principal + interest) * 100) / 100;
      balance = 0;
    } else {
      balance = Math.max(0, Math.round((openBal - principal) * 100) / 100);
    }

    totInterest += interest;
    totPrincipal += principal;

    schedule.push({
      instalment_no: i,
      due_month: `Month ${i}`,
      opening_balance_inr: openBal,
      amount_inr: pmt,
      amount_lakh: pmt / 100000,
      principal_inr: principal,
      interest_inr: interest,
      closing_balance_inr: balance,
      status: i === 1 ? 'Due Month 1' : 'Scheduled',
    });
  }

  return {
    schedule,
    total_principal_inr: Math.round(totPrincipal * 100) / 100,
    total_interest_inr: Math.round(totInterest * 100) / 100,
    total_payments_inr: Math.round((totPrincipal + totInterest) * 100) / 100,
  };
}
