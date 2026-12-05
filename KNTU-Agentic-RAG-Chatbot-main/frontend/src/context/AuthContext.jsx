import { createContext, useContext, useEffect, useRef, useState, useCallback } from 'react'
import * as authService from '../services/authService'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [currentUser, setCurrentUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('kntu_user')) || null
    } catch {
      return null
    }
  })

  const refreshedRef = useRef(false)

  const login = useCallback(async (username, password, options = {}) => {
    const user = await authService.login(username, password, options)
    localStorage.setItem('kntu_user', JSON.stringify(user))
    setCurrentUser(user)
    return user
  }, [])

  const logout = useCallback(async () => {
    try { await authService.logout() } catch { /* ignore */ }
    localStorage.removeItem('kntu_user')
    setCurrentUser(null)
  }, [])

  // Apply server-confirmed profile changes to the local session so the topbar,
  // sidebar, and avatar update immediately. Token is preserved.
  const refreshUser = useCallback((updated) => {
    setCurrentUser((prev) => {
      const merged = { ...(prev || {}), ...(updated || {}) }
      localStorage.setItem('kntu_user', JSON.stringify(merged))
      return merged
    })
  }, [])

  // On first mount, if we already have a session, re-fetch /auth/me. This
  // pulls down any fields that were added to UserOut after the stored entry
  // was created (e.g. admin_level, faculty) — without this, an old token-bag
  // in localStorage makes UI gates like `admin_level === 'super'` evaluate to
  // false even when the user really is the super-admin.
  useEffect(() => {
    if (refreshedRef.current) return
    refreshedRef.current = true
    if (!currentUser) return
    authService.getMe()
      .then((fresh) => {
        if (!fresh) return
        const merged = { ...currentUser, ...fresh }
        localStorage.setItem('kntu_user', JSON.stringify(merged))
        setCurrentUser(merged)
      })
      .catch(() => { /* 401 is already handled by the api interceptor */ })
  }, [])  // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <AuthContext.Provider value={{ currentUser, login, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
