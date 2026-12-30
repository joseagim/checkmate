import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const PATH = '/api/anything'
const BODY = { a: 'x', n: 1 }

const fetchMock = vi.fn<typeof fetch>()

/** Imports the module afresh, because the base URL is read when it loads. */
async function load(apiUrl?: string) {
  vi.resetModules()
  vi.stubEnv('VITE_API_URL', apiUrl)
  return import('./client')
}

const answer = (status: number, body: string) =>
  fetchMock.mockResolvedValue(new Response(body, { status }))

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

describe('request', () => {
  it('FR-INIT-05 posts the body as JSON', async () => {
    const { postJson } = await load()
    answer(200, '{}')
    await postJson(PATH, BODY)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe(`http://localhost:8080${PATH}`)
    expect(init?.method).toBe('POST')
    expect(init?.headers).toEqual({ 'Content-Type': 'application/json' })
    expect(JSON.parse(init?.body as string)).toEqual(BODY)
  })

  it.each([
    [undefined, 'http://localhost:8080'],
    ['', 'http://localhost:8080'],
    ['https://api.example.test', 'https://api.example.test'],
    ['https://api.example.test/', 'https://api.example.test'],
  ])('FR-INIT-05 builds the URL with VITE_API_URL = %j (section 11.6)', async (value, base) => {
    const { postJson } = await load(value)
    answer(200, '{}')
    await postJson(PATH, BODY)
    expect(fetchMock.mock.calls[0][0]).toBe(`${base}${PATH}`)
  })
})

describe('answers', () => {
  it('FR-INIT-05 returns the body of a 200', async () => {
    const { postJson } = await load()
    answer(200, '{"a":[1,null]}')
    await expect(postJson(PATH, BODY)).resolves.toEqual({ a: [1, null] })
  })

  it.each([
    [400, 'VALIDATION_ERROR'],
    [400, 'MALFORMED_REQUEST'],
    [503, 'ENGINE_UNAVAILABLE'],
    [500, 'INTERNAL_ERROR'],
  ])('FR-INIT-07 reports a %i %s with its code', async (status, code) => {
    const { postJson, ApiError } = await load()
    answer(status, JSON.stringify({ error: 'message', code }))
    const error = await postJson(PATH, BODY).catch((caught: unknown) => caught)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status, code })
  })

  it.each([
    ['a 500 that is not JSON', 500, 'Internal Server Error'],
    ['a 502 HTML page', 502, '<html></html>'],
    ['a 500 without code', 500, '{"error":"x"}'],
    ['a 200 that is not JSON', 200, 'e7e5'],
    ['an empty 200', 200, ''],
    ['a 201', 201, '{}'],
  ])('FR-INIT-07 fails on %s', async (_name, status, body) => {
    const { postJson, UnexpectedResponseError } = await load()
    answer(status, body)
    await expect(postJson(PATH, BODY)).rejects.toBeInstanceOf(UnexpectedResponseError)
  })

  it('FR-INIT-07 reports that there is no connection', async () => {
    const { postJson, NetworkError } = await load()
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    await expect(postJson(PATH, BODY)).rejects.toBeInstanceOf(NetworkError)
  })

  it('FR-INIT-07 reports a connection lost while reading the body', async () => {
    const { postJson, NetworkError } = await load()
    const body = new ReadableStream({
      start: (controller) => controller.error(new TypeError('network error')),
    })
    fetchMock.mockResolvedValue(new Response(body, { status: 200 }))
    await expect(postJson(PATH, BODY)).rejects.toBeInstanceOf(NetworkError)
  })

  it('FR-INIT-11 passes the signal on and rejects with the abort reason', async () => {
    const { postJson } = await load()
    const controller = new AbortController()
    fetchMock.mockImplementation((_url, init) => {
      controller.abort()
      return Promise.reject(init?.signal?.reason)
    })
    await expect(postJson(PATH, BODY, controller.signal)).rejects.toMatchObject({
      name: 'AbortError',
    })
    expect(fetchMock.mock.calls[0][1]?.signal).toBe(controller.signal)
  })

  it('FR-INIT-11 reports an abort while reading the body as an abort', async () => {
    const { postJson } = await load()
    const controller = new AbortController()
    const response = new Response('{}', { status: 200 })
    vi.spyOn(response, 'json').mockImplementation(() => {
      controller.abort()
      return Promise.reject(new TypeError('terminated'))
    })
    fetchMock.mockResolvedValue(response)
    await expect(postJson(PATH, BODY, controller.signal)).rejects.toMatchObject({
      name: 'AbortError',
    })
  })
})
