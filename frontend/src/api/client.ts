const DEFAULT_BASE_URL = 'http://localhost:8080'

/** An empty value counts as not set (requirements, section 11.6). */
const BASE_URL = (import.meta.env.VITE_API_URL || DEFAULT_BASE_URL).replace(/\/+$/, '')

/** The API answered with the error body of section 7.2. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string) {
    super(`API error ${status}: ${code}`)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

/** No answer from the server, or the connection was lost while reading it. */
export class NetworkError extends Error {
  constructor(cause: unknown) {
    super('No connection', { cause })
    this.name = 'NetworkError'
  }
}

/** An answer that cannot be read or does not have the expected form. */
export class UnexpectedResponseError extends Error {
  readonly status: number

  constructor(status: number) {
    super(`Unexpected response with status ${status}`)
    this.name = 'UnexpectedResponseError'
    this.status = status
  }
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

async function readJson(response: Response, signal?: AbortSignal): Promise<unknown> {
  try {
    return await response.json()
  } catch (error) {
    // An aborted request rejects with the abort reason, not with a failure.
    signal?.throwIfAborted()
    if (error instanceof SyntaxError) {
      throw new UnexpectedResponseError(response.status)
    }
    throw new NetworkError(error)
  }
}

/**
 * POSTs JSON and returns the body of a 200. It rejects with ApiError,
 * NetworkError, UnexpectedResponseError or, if aborted, the abort reason.
 */
export async function postJson(path: string, body: unknown, signal?: AbortSignal): Promise<unknown> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    })
  } catch (error) {
    signal?.throwIfAborted()
    throw new NetworkError(error)
  }

  const data = await readJson(response, signal)
  if (response.status === 200) {
    return data
  }
  if (!response.ok && isRecord(data) && typeof data.code === 'string') {
    throw new ApiError(response.status, data.code)
  }
  throw new UnexpectedResponseError(response.status)
}
