import api from '../config/api'

export async function login(
  username,
  password,
  { acceptTerms = false, rememberMe = false } = {}
) {
  const { data } = await api.post('/auth/login', {
    username,
    password,
    accept_terms: Boolean(acceptTerms),
    remember_me: Boolean(rememberMe),
  })
  return data
}

export async function logout() {
  await api.post('/auth/logout')
}

export async function getMe() {
  const { data } = await api.get('/auth/me')
  return data
}

export async function updateMe(patch) {
  const { data } = await api.patch('/auth/me', patch)
  return data
}

export async function changePassword(currentPassword, newPassword) {
  const { data } = await api.post('/auth/change-password', {
    current_password: currentPassword,
    new_password: newPassword,
  })
  return data
}

// ---------- Memory APIs ----------

export async function getStudentFacts() {
  const { data } = await api.get('/auth/facts')
  return data
}

export async function addStudentFact(payload) {
  const { data } = await api.post('/auth/facts', payload)
  return data
}

export async function deleteStudentFact(factId) {
  const { data } = await api.delete(`/auth/facts/${factId}`)
  return data
}

export async function clearAllStudentFacts() {
  const { data } = await api.delete('/auth/facts')
  return data
}

export async function getSavedAnswers() {
  const { data } = await api.get('/auth/saved-answers')
  return data
}

export async function saveAnswer(payload) {
  const { data } = await api.post('/auth/saved-answers', payload)
  return data
}

export async function deleteSavedAnswer(answerId) {
  const { data } = await api.delete(`/auth/saved-answers/${answerId}`)
  return data
}
