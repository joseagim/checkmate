---
name: uci
description: Reference for talking to UCI chess engines (Stockfish and CheckMate's custom engine) from the backend with python-chess, with the protocol underneath, the options CheckMate uses and the pitfalls. Use when writing, testing or debugging engine communication.
---

# UCI in CheckMate

UCI is a text protocol: one command per line on the engine's standard input, one answer per line on its standard output. CheckMate's rules are in sections 5.2 (FR-ENG) and 8 (UCI) of `docs/requirements.md`.

## In the backend: python-chess

The backend never writes or parses UCI text. It uses `chess.engine`:

```python
transport, engine = await chess.engine.popen_uci(path)
await engine.configure({"Threads": 1, "Hash": 64})

async with asyncio.timeout(movetime_s + margin_s):
    result = await engine.play(board, chess.engine.Limit(time=movetime_s), options=level_options)

infos = await engine.analyse(board, chess.engine.Limit(time=0.5), multipv=2, game=analysis_id)
score = infos[0]["score"].white()  # White's point of view
```

- `options` last only for that call: python-chess restores the previous ones. Do not set `MultiPV` as an option; use `multipv`.
- A new `game` value makes it send `ucinewgame`.
- Fewer legal moves than `multipv` give fewer results.
- It reads standard error by itself.
- Failures arrive as `chess.engine.EngineError`, `chess.engine.EngineTerminatedError` or `TimeoutError`: discard the process, start another and retry once (FR-ENG-09). A process that timed out is never reused.
- On Windows, engine processes need asyncio's default event loop (Proactor). Do not change it.

## The protocol underneath

Useful for the fake engine of the tests, for debugging, and for the author's engine.

### Start-up handshake

```
> uci
< id name Stockfish ...
< option name Hash type spin default 16 min 1 max ...
< uciok
> setoption name Threads value 1
> setoption name Hash value 64
> isready
< readyok
```

python-chess waits for each answer, and does not send an option that already has that value.

### A search

```
> setoption name MultiPV value 1
> position fen rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1
> go movetime 500
< info depth 18 seldepth 24 multipv 1 score cp -31 nodes ... pv e7e5 g1f3 ...
< bestmove e7e5 ponder g1f3
```

- The search ends with the `bestmove` line. The backend ignores `ponder <move>`.
- `bestmove (none)` means the position has no legal moves (checkmate or stalemate). The backend checks this first and does not call the engine (FR-ENG-13).
- Bound the wait: at most `movetime` plus `engine.timeout-margin-ms` (FR-ENG-08). On timeout or a closed process, discard the process, start another and retry once (FR-ENG-09).

## Evaluations

- In the protocol: the last `info` line of each `multipv` with `score cp <x>` or `score mate <n>`, from the point of view of the **side to move**.
- In python-chess: `info["score"]` is a `PovScore`. Always use `.white()` to store and `.pov(color)` to classify; never negate by hand.
- Analysis uses `multipv=2` (best and second-best move).

## Options CheckMate sets

| Option | Use |
|---|---|
| `Threads` | Always 1 |
| `Hash` | Always 64 |
| `MultiPV` | 1 for moves and trainer, 2 for analysis |
| `Skill Level` | Levels L3 to L5 (0 to 20) |
| `UCI_LimitStrength`, `UCI_Elo` | Levels L6 to L9 (UCI_Elo from 1320 to 3190) |

Each use passes only its own options; full strength needs none.

## Moves

UCI moves are origin and destination plus the promotion piece in lowercase: `e2e4`, `e7e8q`. Castling is the king's move: `e1g1`, `e8c8`. Convert to SAN with `board.san(move)` on the server and `chess.js` in the browser.

## Pitfalls

- **Validation.** Check length, characters and format (TEST-02, TEST-03) and `board.is_valid()` before using a position. A FEN with a line break and `quit` must be rejected, never repaired (NFR-SEC-01).
- **Event loop.** Use the asyncio API, never `SimpleEngine`, which blocks.
- **Leaks.** Return the process to its pool in a `finally` block. On shutdown call `engine.quit()`, and kill the process if it has not exited after 2 s.
- **Perft.** Stockfish answers `go perft <depth>` with the node count of each move and the total; it is the reference for debugging a move generator.
