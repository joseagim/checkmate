// Temporary: deleted in item 14 with the test endpoint (FR-PLAY-17).
import { isRecord, postJson, UnexpectedResponseError } from './client'

/** Stockfish's move in UCI notation, or null if the position has no legal moves. */
export async function requestBestMove(fen: string, signal?: AbortSignal): Promise<string | null> {
  const data = await postJson('/api/test-stockfish', { fen }, signal)
  if (isRecord(data) && (typeof data.bestmove === 'string' || data.bestmove === null)) {
    return data.bestmove
  }
  throw new UnexpectedResponseError(200)
}
