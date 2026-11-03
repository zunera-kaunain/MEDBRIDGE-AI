/**
 * Auth context.
 *
 * Holds the signed-in doctor and exposes register / signIn / signOut.
 * The token lives in localStorage so a refresh keeps you signed in.
 *
 * Trade-off worth knowing: localStorage is readable by any script on the
 * page, so an XSS bug would expose the token. httpOnly cookies avoid that
 * but need CSRF handling and complicate the single-origin deploy. For a
 * locally deployed clinical tool this is an acceptable trade — record the
 * reasoning in DECISIONS.md.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import { ApiError, api, clearToken, getToken, setSessionNotice, setToken } from './api'
import { markSignedOut } from './signOutFlag'
import type { DoctorProfileInput, DoctorPublic, TokenResponse } from '../types'

interface AuthState {
  doctor: DoctorPublic | null
  loading: boolean
  signIn: (email: string, password: string) => Promise<void>
  register: (
    email: string,
    password: string,
    fullName: string,
  ) => Promise<void>
  signInWithGoogle: (credential: string) => Promise<DoctorPublic>
  saveProfile: (profile: DoctorProfileInput) => Promise<void>
  signOut: () => void
  updateDoctor: (d: DoctorPublic) => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [doctor, setDoctor] = useState<DoctorPublic | null>(null)
  const [loading, setLoading] = useState(true)

  // Restore the session on load. A stored token may be expired, so we ask
  // the server rather than trusting it.
  useEffect(() => {
    if (!getToken()) {
      setLoading(false)
      return
    }
    api<DoctorPublic>('/auth/me')
      .then(setDoctor)
      .catch((err) => {
        clearToken()
        if (err instanceof ApiError && err.status === 401) setSessionNotice()
      })
      .finally(() => setLoading(false))
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    const res = await api<TokenResponse>('/auth/login', {
      method: 'POST',
      body: { email, password },
      auth: false,
    })
    setToken(res.access_token)
    setDoctor(res.doctor)
  }, [])

  const register = useCallback(
    async (email: string, password: string, fullName: string) => {
      // The account must confirm its email before it can sign in, so there
      // is no token here — the caller sends the person to "check your email".
      await api('/auth/register', {
        method: 'POST',
        body: { email, password, full_name: fullName },
        auth: false,
      })
    },
    [],
  )

  const signInWithGoogle = useCallback(async (credential: string) => {
    const res = await api<TokenResponse>('/auth/google', {
      method: 'POST',
      body: { credential, role: 'doctor' },
      auth: false,
    })
    setToken(res.access_token)
    setDoctor(res.doctor)
    return res.doctor
  }, [])

  const saveProfile = useCallback(async (profile: DoctorProfileInput) => {
    const updated = await api<DoctorPublic>('/api/doctor/profile', {
      method: 'POST',
      body: profile,
    })
    setDoctor(updated)
  }, [])

  const signOut = useCallback(() => {
    markSignedOut()
    clearToken()
    setDoctor(null)
  }, [])

  const value = useMemo(
    () => ({ doctor, loading, signIn, register, signInWithGoogle, saveProfile, signOut, updateDoctor: setDoctor }),
    [doctor, loading, signIn, register, signInWithGoogle, saveProfile, signOut],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}