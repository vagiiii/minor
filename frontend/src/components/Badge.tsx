import type { ReactNode } from 'react';

type Variant = 'slate' | 'blue' | 'emerald' | 'amber' | 'rose' | 'indigo' | 'purple';

const styles: Record<Variant, string> = {
  slate: 'bg-[#221E24] text-[#D8CBB8] border-[#332D35]',
  blue: 'bg-[#729D94]/15 text-[#9BC4BC] border-[#729D94]/40',
  emerald: 'bg-[#A4B092]/15 text-[#C2CCB3] border-[#A4B092]/40',
  amber: 'bg-[#D4AE75]/15 text-[#E5C99A] border-[#D4AE75]/40',
  rose: 'bg-[#B77F7A]/18 text-[#D8A8A3] border-[#B77F7A]/45',
  indigo: 'bg-[#C78761]/15 text-[#E0AA8A] border-[#C78761]/40',
  purple: 'bg-[#9B8196]/18 text-[#C5AEC1] border-[#9B8196]/45',
};

export function Badge({ children, variant = 'slate' }: { children: ReactNode; variant?: Variant }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide ${styles[variant]}`}>
      {children}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  if (priority === 'HIGH') return <Badge variant="rose">HIGH</Badge>;
  if (priority === 'MEDIUM') return <Badge variant="amber">MEDIUM</Badge>;
  return <Badge variant="slate">LOW</Badge>;
}

export function ClassificationBadge({ classification }: { classification: string }) {
  if (classification === 'VERIFIED_FACT') return <Badge variant="emerald">Verified Fact</Badge>;
  if (classification === 'AI_INTERPRETATION') return <Badge variant="indigo">AI Interpretation</Badge>;
  return <Badge variant="purple">Hypothesis</Badge>;
}

export function StatusBadge({ status }: { status: string }) {
  const s = (status || '').toUpperCase();
  if (s === 'OPEN' || s === 'COMPLETED') return <Badge variant="emerald">{s}</Badge>;
  if (s === 'CLOSED') return <Badge variant="blue">CLOSED</Badge>;
  if (s === 'PROCESSING' || s === 'UNDER_REVIEW') return <Badge variant="amber">{s.replace('_', ' ')}</Badge>;
  if (s === 'FAILED') return <Badge variant="rose">{s}</Badge>;
  return <Badge variant="slate">{s.replace('_', ' ')}</Badge>;
}
