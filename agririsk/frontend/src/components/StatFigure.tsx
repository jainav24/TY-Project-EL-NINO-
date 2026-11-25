import React from 'react';
import { DataTag } from './DataTag';

interface StatFigureProps {
  label: string;
  value: string | number;
  subValue?: string;
  isAssumption?: boolean;
  assumptionNote?: string;
  isSimulated?: boolean;
  delta?: {
    text: string;
    isAdverse?: boolean;
  };
}

export const StatFigure: React.FC<StatFigureProps> = ({
  label,
  value,
  subValue,
  isAssumption,
  assumptionNote,
  isSimulated,
  delta,
}) => {
  return (
    <div className="flex flex-col p-4 bg-white border border-[var(--border-ledger)] rounded-none relative">
      <div className="flex items-center justify-between gap-2 mb-1.5">
        <span className="text-[12px] font-medium uppercase tracking-wider text-[var(--ink-tertiary)]">
          {label}
        </span>
        <div className="flex items-center gap-1.5">
          {isAssumption && (
            <span
              title={assumptionNote || 'Input assumption parameter, not an econometric output.'}
              className="text-[11px] font-mono px-1 py-0.2 border border-stone-300 text-[var(--ink-tertiary)] bg-[var(--bg-subtle)] cursor-help"
            >
              Assumption
            </span>
          )}
          {isSimulated && <DataTag isSimulated />}
        </div>
      </div>

      <div className="flex items-baseline gap-2">
        <span className="text-[26px] font-semibold tabular-nums text-[var(--ink-primary)] leading-tight">
          {value}
        </span>
        {subValue && (
          <span className="text-[13px] text-[var(--ink-secondary)] tabular-nums">
            {subValue}
          </span>
        )}
      </div>

      {delta && (
        <div className="mt-1 flex items-center gap-1 text-[12px] tabular-nums">
          <span
            className={
              delta.isAdverse
                ? 'text-[var(--hazard-critical)] font-medium'
                : 'text-[var(--ink-secondary)]'
            }
          >
            {delta.text}
          </span>
        </div>
      )}
    </div>
  );
};
