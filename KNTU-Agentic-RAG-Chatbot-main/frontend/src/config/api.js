import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
})

// Attach X-Demo-User header from localStorage on every request
api.interceptors.request.use((config) => {
  const user = localStorage.getItem('kntu_user')
  if (user) {
    try {
      const parsed = JSON.parse(user)
      config.headers['X-Demo-User'] = parsed.username
    } catch {
      /* ignore malformed storage */
    }
  }
  return config
})

// Redirect to login on 401
api.interceptors.response.use(
  (res) => res,
  (err) => {
    // A failed sign-in is handled inline on /login; redirecting (and therefore
    // reloading) would erase the field-level error. Only session expiry on
    // other endpoints bounces to the login page.
    const isLoginRequest = err.config?.url?.includes('/auth/login')
    if (err.response?.status === 401 && !isLoginRequest) {
      localStorage.removeItem('kntu_user')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

export default api
