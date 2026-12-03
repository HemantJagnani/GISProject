import type { ReactNode } from 'react';
import { AlertTriangle, Info } from 'lucide-react';

export function ScopeBanner({
  tone = 'neutral',
  children,
}: {
  tone?: 'neutral' | 'info' | 'warn';
  children: ReactNode;
}) {
  return (
    <div className={`scope-banner ${tone === 'neutral' ? '' : tone}`} role="note">
      {tone === 'warn' ? (
        <AlertTriangle size={15} style={{ flexShrink: 0, marginTop: 1 }} aria-hidden="true" />
      ) : (
        <Info size={15} style={{ flexShrink: 0, marginTop: 1 }} aria-hidden="true" />
      )}
      <div>{children}</div>
    </div>
  );
}

export function StatusBadge({
  tone = 'neutral',
  children,
}: {
  tone?: 'neutral' | 'ok' | 'warn' | 'danger' | 'info';
  children: ReactNode;
}) {
  return <span className={`status-badge ${tone}`}>{children}</span>;
}

export function StateNotice({
  title,
  message,
  tone = 'neutral',
}: {
  title: string;
  message: string;
  tone?: 'neutral' | 'warn' | 'danger';
}) {
  return (
    <div
      className="surface-subtle"
      role={tone === 'danger' ? 'alert' : 'status'}
      style={
        tone === 'danger'
          ? {
              background: 'var(--status-danger-bg)',
              borderColor: 'var(--status-danger-border)',
              color: 'var(--status-danger-text)',
            }
          : tone === 'warn'
          ? {
              background: 'var(--status-warn-bg)',
              borderColor: 'var(--status-warn-border)',
              color: 'var(--status-warn-text)',
            }
          : undefined
      }
    >
      <div style={{ fontWeight: 700, fontSize: 'var(--text-sm)', marginBottom: 3 }}>{title}</div>
      <div style={{ fontSize: 'var(--text-xs)' }}>{message}</div>
    </div>
  );
}

export function KvRow({ label, value }: { label: ReactNode; value: ReactNode }) {
  return (
    <div className="kv-row">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
