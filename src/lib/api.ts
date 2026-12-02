const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')
export const apiUrl = (path: string) => `${base}${path}`

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const multipart = options?.body instanceof FormData
  const response = await fetch(apiUrl(path), {
    ...options,
    signal: options?.signal || AbortSignal.timeout(multipart ? 1800000 : 15000),
    credentials: 'same-origin',
    headers: { ...(multipart ? {} : { 'Content-Type': 'application/json' }), ...options?.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { error?: string } | null
    throw Object.assign(new Error(body?.error || `The backend returned ${response.status}.`), { status: response.status, body })
  }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>
}
