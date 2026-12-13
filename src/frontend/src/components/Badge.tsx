import type { ReactNode } from 'react';

interface BadgeProps {
  tone?: string;
  children: ReactNode;
  title?: string;
}

/** Small inline label; `tone` maps to a CSS modifier (success, warning, danger, neutral, info, accent). */
export function Badge({ tone = 'neutral', children, title }: BadgeProps) {
  return (
    <span className={`badge badge-${tone}`} title={title}>
      {children}
    </span>
  );
}
