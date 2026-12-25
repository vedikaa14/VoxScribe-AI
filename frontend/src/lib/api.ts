
const API_BASE_URL = 'http://127.0.0.1:8001'

export async function getMyProfile(idToken: string) {
  const response = await fetch(`${API_BASE_URL}/auth/me`, {
    method: 'GET',
    headers: {
      Authorization: `Bearer ${idToken}`,
      Accept: 'application/json',
    },
  })

  if (!response.ok) {
    throw new Error(`Profile request failed: ${response.status}`)
  }

  return response.json()
}
