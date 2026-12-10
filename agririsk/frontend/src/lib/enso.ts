/**
 * Classify ONI anomaly into standard 3-phase ENSO classification.
 * - El Nino: ONI >= +0.5 °C
 * - La Nina: ONI <= -0.5 °C
 * - Neutral: -0.5 °C < ONI < +0.5 °C
 */
export function classifyEnsoPhase(
  oni: number | null | undefined,
  elNinoMin: number = 0.5,
  laNinaMax: number = -0.5
): string {
  if (oni === null || oni === undefined || isNaN(oni)) return 'Neutral';
  if (oni >= elNinoMin) return 'El Nino';
  if (oni <= laNinaMax) return 'La Nina';
  return 'Neutral';
}
