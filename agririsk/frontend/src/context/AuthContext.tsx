import React, { createContext, useContext, useEffect, useState } from 'react';
import { fetchMe, loginDemoUser, loginUser, logoutUser, registerUser, updateProfile } from '../lib/api';
import type { User, LoginPayload, RegisterPayload, ProfileUpdatePayload } from '../lib/api';

interface AuthContextType {
  user: User | null;
  isLoading: boolean;
  login: (payload: LoginPayload) => Promise<User>;
  loginDemo: () => Promise<User>;
  register: (payload: RegisterPayload) => Promise<User>;
  updateUserProfile: (payload: ProfileUpdatePayload) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const refreshUser = async () => {
    try {
      const u = await fetchMe();
      setUser(u);
    } catch {
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  const login = async (payload: LoginPayload) => {
    const u = await loginUser(payload);
    setUser(u);
    return u;
  };

  const loginDemo = async () => {
    const u = await loginDemoUser();
    setUser(u);
    return u;
  };

  const register = async (payload: RegisterPayload) => {
    const u = await registerUser(payload);
    setUser(u);
    return u;
  };

  const updateUserProfile = async (payload: ProfileUpdatePayload) => {
    const u = await updateProfile(payload);
    setUser(u);
    return u;
  };

  const logout = async () => {
    await logoutUser();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, login, loginDemo, register, updateUserProfile, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
