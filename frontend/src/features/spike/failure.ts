import { ApiError, NetworkError } from '../../api/client'
import type { Failure } from './reducer'

/** Which message a failed request shows (FR-INIT-07). */
export function toFailure(error: unknown): Failure {
  if (error instanceof NetworkError) {
    return 'noConnection'
  }
  if (error instanceof ApiError && error.code === 'ENGINE_UNAVAILABLE') {
    return 'engineUnavailable'
  }
  return 'other'
}
