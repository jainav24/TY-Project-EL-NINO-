import React from 'react';

interface EmptyStateProps {
  message?: string;
  actionText?: string;
  onAction?: () => void;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  message = 'No notified units match this filter.',
  actionText = 'Reset Filters',
  onAction,
}) => {
  return (
    <div className="flex flex-col items-center justify-center p-8 bg-white border border-dashed border-[var(--border-strong)] text-center my-4">
      <div className="w-8 h-8 rounded-full border border-[var(--border-strong)] flex items-center justify-center text-[var(--ink-tertiary)] mb-3">
        —
      </div>
      <p className="text-[13px] font-medium text-[var(--ink-primary)] mb-1">
        {message}
      </p>
      <p className="text-[12px] text-[var(--ink-secondary)] max-w-sm mb-4">
        Try broadening the selected season, district criteria, or reset parameters to default pilot values.
      </p>
      {onAction && (
        <button
          type="button"
          onClick={onAction}
          className="px-3 py-1.5 text-[12px] font-medium bg-[var(--bg-subtle)] hover:bg-stone-200 text-[var(--ink-primary)] border border-[var(--border-strong)] rounded-xs transition-colors"
        >
          {actionText}
        </button>
      )}
    </div>
  );
};
