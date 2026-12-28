// State-changing requests need the backend's SSE_INTERNAL_TOKEN. It is typed in
// by the user and kept for this browser tab only, never built into the bundle.
const TOKEN_KEY = 'residualedge.token'

export async function authFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const send = (token: string) => {
    const headers = new Headers(init.headers)
    if (token) headers.set('X-Internal-Token', token)
    return fetch(url, { ...init, headers })
  }

  const res = await send(sessionStorage.getItem(TOKEN_KEY) ?? '')
  if (res.status !== 403) return res

  const token = window.prompt('Enter the backend access token (SSE_INTERNAL_TOKEN):')?.trim()
  if (!token) return res
  const retried = await send(token)
  if (retried.status !== 403) sessionStorage.setItem(TOKEN_KEY, token)
  return retried
}
