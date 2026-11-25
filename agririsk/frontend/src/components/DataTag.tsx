import React from 'react';

interface DataTagProps {
  source?: string;
  isSimulated?: boolean;
  className?: string;
}

export const DataTag: React.FC<DataTagProps> = ({
  source = 'synthetic',
  isSimulated,
  className = '',
}) => {
  const simulated = isSimulated ?? (source.toLowerCase() === 'synthetic' || source.toLowerCase() === 'simulated');

  if (simulated) {
    return (
      <span
        role="status"
        aria-label="Simulated data marker"
        className={`inline-flex items-center px-1.5 py-0.5 text-[11px] font-medium tracking-wide uppercase rounded-xs border border-amber-300 ${className}`}
        style={{
          backgroundColor: 'var(--tag-sim-bg)',
          color: 'var(--tag-sim-text)',
        }}
      >
        Simulated data
      </span>
    );
  }

  return (
    <span
      role="status"
      aria-label="Observed data marker"
      className={`inline-flex items-center px-1.5 py-0.5 text-[11px] font-medium tracking-wide uppercase rounded-xs border border-stone-300 ${className}`}
      style={{
        backgroundColor: 'var(--bg-subtle)',
        color: 'var(--ink-secondary)',
      }}
    >
      Observed
    </span>
  );
};
