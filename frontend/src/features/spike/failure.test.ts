import { describe, expect, it } from 'vitest'
import { ApiError, NetworkError, UnexpectedResponseError } from '../../api/client'
import { toFailure } from './failure'

describe('toFailure', () => {
  it('FR-INIT-07 maps a 503 ENGINE_UNAVAILABLE to the engine message', () => {
    expect(toFailure(new ApiError(503, 'ENGINE_UNAVAILABLE'))).toBe('engineUnavailable')
  })

  it('FR-INIT-07 maps a network error to the connection message', () => {
    expect(toFailure(new NetworkError(new TypeError('Failed to fetch')))).toBe('noConnection')
  })

  it.each([
    ['a validation error', new ApiError(400, 'VALIDATION_ERROR')],
    ['an internal error', new ApiError(500, 'INTERNAL_ERROR')],
    ['another 503', new ApiError(503, 'SOMETHING_ELSE')],
    ['an unreadable answer', new UnexpectedResponseError(503)],
    ['any other error', new Error('boom')],
    ['nothing', undefined],
  ])('FR-INIT-07 maps %s to the generic message', (_name, error) => {
    expect(toFailure(error)).toBe('other')
  })
})
