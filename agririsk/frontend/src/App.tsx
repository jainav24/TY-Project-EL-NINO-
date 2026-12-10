import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { MetaProvider } from './context/MetaContext'
import { ApplyQuote } from './pages/ApplyQuote'
import { PolicyRegister } from './pages/PolicyRegister'
import { InsurerDashboard } from './pages/InsurerDashboard'
import { ScenarioLab } from './pages/ScenarioLab'
import { FarmerAdvisory } from './pages/FarmerAdvisory'
import { ModelCardPage } from './pages/ModelCard'
import { AccountPage } from './pages/AccountPage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      retry: 1,
    },
  },
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <MetaProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              {/* Landing route: send to /apply (Prediction-First Platform) */}
              <Route path="/" element={<Navigate to="/apply" replace />} />
              <Route path="/apply" element={<ApplyQuote />} />
              <Route path="/quote" element={<Navigate to="/apply" replace />} />

              {/* Account & My Policies */}
              <Route path="/account" element={<AccountPage />} />

              {/* Policy Register */}
              <Route path="/policies" element={<PolicyRegister />} />

              {/* Data Analysis & Scenario Lab */}
              <Route path="/analysis" element={<InsurerDashboard />} />
              <Route path="/analysis/scenarios" element={<ScenarioLab />} />
              <Route path="/dashboard" element={<Navigate to="/analysis" replace />} />

              {/* Public Farmer Advisory */}
              <Route path="/advisory" element={<FarmerAdvisory />} />
              <Route path="/advisory/:district/:crop" element={<FarmerAdvisory />} />

              {/* Model Card */}
              <Route path="/model-card" element={<ModelCardPage />} />

              {/* Fallback */}
              <Route path="*" element={<Navigate to="/apply" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </MetaProvider>
    </QueryClientProvider>
  )
}
