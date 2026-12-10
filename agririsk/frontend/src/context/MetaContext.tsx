import React, { createContext, useContext } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchMeta, type MetaResponse } from '../lib/api';
import { ErrorState } from '../components/ErrorState';

interface MetaContextValue {
  meta: MetaResponse;
}

const MetaContext = createContext<MetaContextValue | null>(null);

export const MetaProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['platform-meta'],
    queryFn: fetchMeta,
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });

  if (isLoading) {
    return (
      <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--ink-secondary)] flex items-center justify-center p-6 font-sans text-[13px]">
        Loading platform configuration...
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div className="min-h-screen bg-[var(--bg-canvas)] flex items-center justify-center p-6">
        <div className="max-w-lg w-full">
          <ErrorState
            message={`Failed to load platform metadata from server: ${(error as Error)?.message || 'Service unavailable'}`}
            onRetry={() => refetch()}
          />
        </div>
      </div>
    );
  }

  return <MetaContext.Provider value={{ meta: data }}>{children}</MetaContext.Provider>;
};

export function useMeta(): MetaResponse {
  const ctx = useContext(MetaContext);
  if (!ctx) {
    throw new Error('useMeta must be used within MetaProvider');
  }
  return ctx.meta;
}
