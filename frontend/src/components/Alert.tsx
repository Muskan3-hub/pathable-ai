import type { ReactNode } from 'react';

type AlertProps = {
  tone?: 'error' | 'success';
  children: ReactNode;
};

export function Alert({ tone = 'error', children }: AlertProps) {
  const classes =
    tone === 'error'
      ? 'border-red-200 bg-red-50 text-red-700'
      : 'border-emerald-200 bg-emerald-50 text-emerald-700';

  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`rounded-lg border px-3 py-2 text-sm ${classes}`}
    >
      {children}
    </div>
  );
}
