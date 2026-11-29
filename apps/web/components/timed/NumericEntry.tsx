import { validateEntry } from "@/lib/entry";

export default function NumericEntry({ value, onChange }: {
  value: string;
  onChange: (value: string) => void;
}) {
  const validation = validateEntry(value);
  const reason = value && !validation.ok ? validation.reason : "";

  return (
    <div className="tr-numeric">
      <label htmlFor="tr-numeric-answer">Your answer</label>
      <input id="tr-numeric-answer" data-timed-entry type="text" inputMode="text" autoComplete="off"
        spellCheck={false} maxLength={40} value={value} onChange={event => onChange(event.target.value)}
        aria-invalid={!!reason} aria-describedby={reason ? "tr-entry-error" : undefined} />
      <p id="tr-entry-error" className="tr-entry-error" role="status" hidden={!reason}>{reason}</p>
    </div>
  );
}
