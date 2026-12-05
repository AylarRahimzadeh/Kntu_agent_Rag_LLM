import api from '../config/api'

/** Aggregate, public counts for the landing page (roadmap 1.4). */
export async function getLandingStats() {
  const response = await api.get('/public/landing-stats')
  return response.data
}
