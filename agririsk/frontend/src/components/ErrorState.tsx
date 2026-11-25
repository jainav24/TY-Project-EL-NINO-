import React from 'react';

interface ErrorStateProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
}

export const ErrorState: React.FC<ErrorStateProps> = ({
  title = 'Actuarial Service Error',
  message = 'Unable to connect to the risk estimation backend or compute survival curves.',
  onRetry,
}) => {
  return (
    <div className="flex flex-col items-center justify-center p-8 bg-red-50/50 border border-red-200 text-center my-4">
      <div className="w-8 h-8 rounded-full bg-red-100 border border-red-300 flex items-center justify-center text-[var(--hazard-critical)] font-bold mb-3">
        !
      </div>
      <h3 className="text-[14px] font-semibold text-[var(--hazard-critical)] mb-1">
        {title}
      </h3>
      <p className="text-[12px] text-[var(--ink-secondary)] max-w-md mb-4">
        {message}
      </p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="px-4 py-1.5 text-[12px] font-semibold bg-white hover:bg-stone-50 text-[var(--hazard-critical)] border border-red-300 rounded-xs transition-colors shadow-xs"
        >
          Retry Request
        </button>
      )}
    </div>
  );
};
