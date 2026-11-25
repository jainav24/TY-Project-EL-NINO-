/**
 * Classify ONI anomaly into standard 3-phase ENSO classification.
 * - El Nino: ONI >= +0.5 °C
 * - La Nina: ONI <= -0.5 °C
 * - Neutral: -0.5 °C < ONI < +0.5 °C
 */
export function classifyEnsoPhase(oni: number | null | undefined): string {
  if (oni === null || oni === undefined || isNaN(oni)) return 'Neutral';
  if (oni >= 0.5) return 'El Nino';
  if (oni <= -0.5) return 'La Nina';
  return 'Neutral';
}
