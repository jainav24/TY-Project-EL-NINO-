import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AppShell } from '../components/AppShell';
import { useAuth } from '../context/AuthContext';
import { useMeta } from '../context/MetaContext';
import { fetchMyPolicies, deleteAccount } from '../lib/api';
import type { PolicyRecord } from '../lib/api';

export const AccountPage: React.FC = () => {
  const { user, isLoading, login, register, logout, refreshUser } = useAuth();
  const meta = useMeta();
  const navigate = useNavigate();

  // Auth form state if unauthenticated
  const [authMode, setAuthMode] = useState<'signin' | 'register'>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [consent, setConsent] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Deletion modal state
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');
  const [deleteConfirmed, setDeleteConfirmed] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  // Copy indicator
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const { data: myPolicies = [], isLoading: policiesLoading } = useQuery<PolicyRecord[]>({
    queryKey: ['myPolicies', user?.id],
    queryFn: fetchMyPolicies,
    enabled: !!user,
  });

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    setIsSubmitting(true);
    try {
      await login({ email, password });
      setEmail('');
      setPassword('');
    } catch (err: any) {
      setAuthError(err.message || 'Login failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRegisterSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    if (password !== confirmPassword) {
      setAuthError('Passwords do not match.');
      return;
    }
    if (!consent) {
      setAuthError('Please agree to demo consent terms.');
      return;
    }
    setIsSubmitting(true);
    try {
      await register({
        name,
        email,
        password,
        confirm_password: confirmPassword,
        consent,
      });
      setName('');
      setEmail('');
      setPassword('');
      setConfirmPassword('');
      setConsent(false);
    } catch (err: any) {
      setAuthError(err.message || 'Registration failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setDeleteError(null);
    if (!deleteConfirmed) {
      setDeleteError('Please check the confirmation box.');
      return;
    }
    setIsDeleting(true);
    try {
      await deleteAccount({ password: deletePassword, confirm: true });
      await refreshUser();
      setShowDeleteModal(false);
      navigate('/apply');
    } catch (err: any) {
      setDeleteError(err.message || 'Failed to delete account.');
    } finally {
      setIsDeleting(false);
    }
  };

  const handleCopyId = (id: string) => {
    navigator.clipboard.writeText(id);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2500);
  };

  return (
    <AppShell>
      <div className="max-w-5xl mx-auto px-4 py-8 space-y-8">
        {isLoading ? (
          <div className="p-8 text-center bg-white rounded-xl shadow-sm border border-slate-200">
            <div className="animate-spin inline-block w-8 h-8 border-4 border-emerald-600 border-t-transparent rounded-full mb-3" />
            <p className="text-slate-600 font-medium">Loading account details...</p>
          </div>
        ) : !user ? (
          /* Unauthenticated State: Sign In / Register Card */
          <div className="max-w-md mx-auto bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
            <div className="flex border-b border-slate-200">
              <button
                type="button"
                onClick={() => { setAuthMode('signin'); setAuthError(null); }}
                className={`flex-1 py-3 text-center text-sm font-semibold transition-colors ${
                  authMode === 'signin'
                    ? 'border-b-2 border-emerald-600 text-emerald-700 bg-emerald-50/50'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => { setAuthMode('register'); setAuthError(null); }}
                className={`flex-1 py-3 text-center text-sm font-semibold transition-colors ${
                  authMode === 'register'
                    ? 'border-b-2 border-emerald-600 text-emerald-700 bg-emerald-50/50'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                Create Account
              </button>
            </div>

            <div className="p-6">
              {authError && (
                <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-xs rounded-lg">
                  {authError}
                </div>
              )}

              {authMode === 'signin' ? (
                <form onSubmit={handleLoginSubmit} className="space-y-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address</label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="farmer@example.com"
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••••"
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className="w-full py-2.5 px-4 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-sm rounded-lg shadow-sm transition-colors disabled:opacity-60"
                  >
                    {isSubmitting ? 'Signing In...' : 'Sign In'}
                  </button>
                </form>
              ) : (
                <form onSubmit={handleRegisterSubmit} className="space-y-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Full Legal Name</label>
                    <input
                      type="text"
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="e.g. Full Name"
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                    <p className="text-[11px] text-slate-500 mt-0.5">Unicode and Devanagari script supported.</p>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address</label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="farmer@example.com"
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder={`Min ${meta.validation.password_len.min} characters`}
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Confirm Password</label>
                    <input
                      type="password"
                      required
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Repeat password"
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                  <div className="pt-1">
                    <label className="flex items-start gap-2 text-xs text-slate-600 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={consent}
                        onChange={(e) => setConsent(e.target.checked)}
                        className="mt-0.5 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
                      />
                      <span>
                        I understand this is an academic research simulation. Credentials and policies are stored for demo purposes only.
                      </span>
                    </label>
                  </div>
                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className="w-full py-2.5 px-4 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-sm rounded-lg shadow-sm transition-colors disabled:opacity-60"
                  >
                    {isSubmitting ? 'Creating Account...' : 'Register Account'}
                  </button>
                </form>
              )}
            </div>
          </div>
        ) : (
          /* Authenticated Profile View */
          <>
            {/* Profile Overview Card */}
            <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-6">
              <div className="space-y-1">
                <div className="flex items-center gap-3">
                  <h2 className="text-xl font-bold text-slate-900">{user.name}</h2>
                  <span className="px-2.5 py-0.5 text-xs font-semibold rounded-full bg-emerald-100 text-emerald-800 uppercase tracking-wide">
                    {user.role}
                  </span>
                </div>
                <p className="text-sm text-slate-600">{user.email}</p>
                <div className="flex items-center gap-4 text-xs text-slate-500 pt-1">
                  <span>Member since: {new Date(user.created_at).toLocaleDateString()}</span>
                  <span>•</span>
                  <span>Consent: {user.consent_text_version}</span>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={logout}
                  className="px-4 py-2 border border-slate-300 hover:bg-slate-50 text-slate-700 text-sm font-semibold rounded-lg transition-colors"
                >
                  Sign Out
                </button>
                <button
                  type="button"
                  onClick={() => setShowDeleteModal(true)}
                  className="px-4 py-2 border border-red-200 hover:bg-red-50 text-red-600 text-sm font-semibold rounded-lg transition-colors"
                >
                  Delete Account
                </button>
              </div>
            </div>

            {/* My Policies Section */}
            <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-lg font-bold text-slate-900">My Registered Policies</h3>
                  <p className="text-xs text-slate-500">Policies bound to your account with clean public identifiers.</p>
                </div>
                <Link
                  to="/apply"
                  className="px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-lg shadow-sm transition-colors"
                >
                  + Apply for New Policy
                </Link>
              </div>

              {policiesLoading ? (
                <div className="py-8 text-center text-sm text-slate-500">Loading your policies...</div>
              ) : myPolicies.length === 0 ? (
                <div className="py-12 text-center border-2 border-dashed border-slate-200 rounded-xl space-y-3">
                  <div className="text-slate-400 text-3xl">📋</div>
                  <p className="text-sm font-medium text-slate-700">No policies registered yet</p>
                  <p className="text-xs text-slate-500 max-w-sm mx-auto">
                    You have not bound any crop insurance policies. Complete the underwriting process to generate a policy.
                  </p>
                  <Link
                    to="/apply"
                    className="inline-block mt-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-lg shadow-sm"
                  >
                    Start Quote Application
                  </Link>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-50/75 text-slate-600">
                        <th className="py-2.5 px-3 font-semibold">Public Policy ID</th>
                        <th className="py-2.5 px-3 font-semibold">Holding / Crop</th>
                        <th className="py-2.5 px-3 font-semibold">Season</th>
                        <th className="py-2.5 px-3 font-semibold text-right">Sum Insured</th>
                        <th className="py-2.5 px-3 font-semibold text-right">Farmer Share</th>
                        <th className="py-2.5 px-3 font-semibold text-center">Status</th>
                        <th className="py-2.5 px-3 font-semibold">Issued Date</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {myPolicies.map((p) => {
                        const displayId = p.public_policy_id || p.policy_id;
                        return (
                          <tr key={p.policy_id} className="hover:bg-slate-50/75 transition-colors">
                            <td className="py-2.5 px-3 font-mono font-semibold text-emerald-800">
                              <div className="flex items-center gap-1.5">
                                <span>{displayId}</span>
                                <button
                                  type="button"
                                  onClick={() => handleCopyId(displayId)}
                                  title="Copy Policy ID"
                                  className="text-slate-400 hover:text-slate-600 p-0.5"
                                >
                                  {copiedId === displayId ? '✓' : '📋'}
                                </button>
                              </div>
                            </td>
                            <td className="py-2.5 px-3 text-slate-800">
                              <span className="font-semibold">{p.district}</span> • {p.crop}
                              {p.area_acres && <span className="text-slate-500"> ({p.area_acres} ac)</span>}
                            </td>
                            <td className="py-2.5 px-3 text-slate-600">{p.season} {p.year}</td>
                            <td className="py-2.5 px-3 text-right font-medium text-slate-800">
                              ₹{(p.total_sum_insured_inr || 0).toLocaleString('en-IN')}
                            </td>
                            <td className="py-2.5 px-3 text-right font-semibold text-emerald-700">
                              ₹{(p.farmer_premium_inr || 0).toLocaleString('en-IN')}
                            </td>
                            <td className="py-2.5 px-3 text-center">
                              <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                                p.status === 'Active' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-700'
                              }`}>
                                {p.status}
                              </span>
                            </td>
                            <td className="py-2.5 px-3 text-slate-500">
                              {new Date(p.created_at || (p as any).issued_at).toLocaleDateString()}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Privacy & DPDP Notice */}
            <div className="bg-slate-50 rounded-xl p-4 border border-slate-200 text-xs text-slate-600 space-y-1">
              <span className="font-semibold text-slate-700">Privacy & Data Protection Notice:</span>
              <p>
                In compliance with academic demonstration standards and DPDP Act 2023 principles, your password is saved as a secure Argon2id hash.
                Emails in the shared policy register are masked. Deleting your account will completely purge your credentials and anonymise any existing policies.
              </p>
              <p>
                <Link to="/policies" className="text-emerald-700 underline font-medium">View Public Policy Register</Link>
                {' '}&bull;{' '}
                <Link to="/advisory" className="text-emerald-700 underline font-medium">Check Farmer Advisory</Link>
              </p>
            </div>
          </>
        )}

        {/* Delete Account Modal */}
        {showDeleteModal && (
          <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
            <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl border border-slate-200 space-y-4">
              <div className="flex items-center gap-3 text-red-600">
                <span className="text-2xl">⚠️</span>
                <h3 className="text-lg font-bold">Delete Demo Account</h3>
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                This action is permanent. All active sessions will be terminated, your user record will be deleted, and any issued policies will be permanently anonymised (<code className="bg-slate-100 px-1 rounded">user_id = NULL</code>).
              </p>

              {deleteError && (
                <div className="p-3 bg-red-50 border border-red-200 text-red-700 text-xs rounded-lg">
                  {deleteError}
                </div>
              )}

              <form onSubmit={handleDeleteAccount} className="space-y-4 pt-1">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Enter Password to Confirm</label>
                  <input
                    type="password"
                    required
                    value={deletePassword}
                    onChange={(e) => setDeletePassword(e.target.value)}
                    placeholder="••••••••••"
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-red-500 focus:outline-none"
                  />
                </div>
                <label className="flex items-start gap-2 text-xs text-slate-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={deleteConfirmed}
                    onChange={(e) => setDeleteConfirmed(e.target.checked)}
                    className="mt-0.5 rounded border-slate-300 text-red-600 focus:ring-red-500"
                  />
                  <span>I confirm that I want to delete my demo account and anonymise my policies.</span>
                </label>
                <div className="flex items-center justify-end gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => { setShowDeleteModal(false); setDeleteError(null); }}
                    className="px-4 py-2 border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold rounded-lg"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isDeleting}
                    className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white text-xs font-semibold rounded-lg shadow-sm disabled:opacity-60"
                  >
                    {isDeleting ? 'Deleting...' : 'Confirm Deletion'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
};
