import React from 'react';

interface SectionHeadingProps {
  title: string;
  subtitle?: string;
  metaSlot?: React.ReactNode;
}

export const SectionHeading: React.FC<SectionHeadingProps> = ({
  title,
  subtitle,
  metaSlot,
}) => {
  return (
    <div className="flex flex-col sm:flex-row sm:items-baseline justify-between gap-2 pb-2.5 mb-4 border-b border-[var(--border-strong)]">
      <div>
        <h2 className="text-[18px] font-semibold text-[var(--ink-primary)] font-serif tracking-tight">
          {title}
        </h2>
        {subtitle && (
          <p className="text-[12px] text-[var(--ink-secondary)] mt-0.5">
            {subtitle}
          </p>
        )}
      </div>
      {metaSlot && <div className="flex items-center gap-2">{metaSlot}</div>}
    </div>
  );
};
