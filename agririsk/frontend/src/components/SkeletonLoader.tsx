import React from 'react';

export const SkeletonLoader: React.FC = () => {
  return (
    <div className="animate-pulse space-y-6">
      {/* KPI Stats Skeleton */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-24 bg-stone-200/60 border border-[var(--border-ledger)]" />
        ))}
      </div>

      {/* Analytics 6:6 Row Skeleton */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 h-96 bg-stone-200/60 border border-[var(--border-ledger)]" />
        <div className="lg:col-span-5 h-96 bg-stone-200/60 border border-[var(--border-ledger)]" />
      </div>

      {/* Reserve Table Skeleton */}
      <div className="h-64 bg-stone-200/60 border border-[var(--border-ledger)]" />
    </div>
  );
};
