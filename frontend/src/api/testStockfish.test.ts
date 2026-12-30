// Temporary: deleted in item 14 with testStockfish.ts (FR-PLAY-17).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, UnexpectedResponseError } from './client'
import { requestBestMove } from './testStockfish'

const FEN = 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1'

const fetchMock = vi.fn<typeof fetch>()

const answer = (status: number, body: string) =>
  fetchMock.mockResolvedValue(new Response(body, { status }))

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => vi.unstubAllGlobals())

describe('requestBestMove', () => {
  it('FR-INIT-05 posts only the FEN to the test endpoint, without movetime', async () => {
    answer(200, '{"bestmove":"e7e5"}')
    const controller = new AbortController()
    await requestBestMove(FEN, controller.signal)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toMatch(/\/api\/test-stockfish$/)
    expect(JSON.parse(init?.body as string)).toEqual({ fen: FEN })
    expect(init?.signal).toBe(controller.signal)
  })

  it.each(['e7e5', null])('FR-INIT-05 returns the bestmove %j of a 200', async (bestmove) => {
    answer(200, JSON.stringify({ bestmove }))
    await expect(requestBestMove(FEN)).resolves.toBe(bestmove)
  })

  it.each(['{}', '{"bestmove":5}', '["e7e5"]', 'null', '"e7e5"'])(
    'FR-INIT-07 fails on a 200 with the body %s',
    async (body) => {
      answer(200, body)
      await expect(requestBestMove(FEN)).rejects.toBeInstanceOf(UnexpectedResponseError)
    },
  )

  it('FR-INIT-07 passes on the error of the API', async () => {
    answer(503, '{"error":"Engine unavailable","code":"ENGINE_UNAVAILABLE"}')
    await expect(requestBestMove(FEN)).rejects.toBeInstanceOf(ApiError)
  })
})
