export const FIVE_MINUTES = 5 * 60;
export const FIVE_ALERT_MS = 20_000;

export function serverOffset(serverNow: string, clientNow: number): number {
  return Date.parse(serverNow) - clientNow;
}

export function remainingSeconds(deadlineAt: string, clientNow: number, offset: number): number {
  return (Date.parse(deadlineAt) - (clientNow + offset)) / 1000;
}

export function formatClock(seconds: number): string {
  const whole = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}
