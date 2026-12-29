"""Validation of the positions that reach an engine (TEST-02, TEST-03, TEST-08, NFR-SEC-01)."""

import re

import chess

MAX_FEN_LENGTH = 100
SQUARES_PER_RANK = 8
# The limit of the 75-move rule. Stockfish 19 exits with a halfmove clock over 32767 or a fullmove
# number over 100000.
MAX_HALFMOVE_CLOCK = 150
MAX_FULLMOVE_NUMBER = 9999

# `[0-9]` and not `\d`, which also accepts the digits of other alphabets.
PLACEMENT = re.compile(r"[pnbrqkPNBRQK1-8]+(?:/[pnbrqkPNBRQK1-8]+){7}")
SIDE_TO_MOVE = re.compile(r"[wb]")
CASTLING = re.compile(r"-|(?=.)K?Q?k?q?")
EN_PASSANT = re.compile(r"-|[a-h][36]")
NUMBER = re.compile(r"[0-9]+")


def squares_of_rank(rank: str) -> int:
    """Count the squares that a rank of the piece placement describes."""
    return sum(int(symbol) if symbol in "12345678" else 1 for symbol in rank)


def is_number_between(text: str, minimum: int, maximum: int) -> bool:
    """Tell whether a text is a whole number, in ASCII digits, within some limits."""
    return NUMBER.fullmatch(text) is not None and minimum <= int(text) <= maximum


def has_fen_syntax(fen: str) -> bool:
    """Tell whether a text has the length, the characters and the format of a FEN."""
    if len(fen) > MAX_FEN_LENGTH:
        return False
    fields = fen.split(" ")
    if len(fields) != 6:
        return False
    placement, side_to_move, castling, en_passant, halfmove_clock, fullmove_number = fields
    # Every field is matched whole, so no line break or control character passes.
    return (
        PLACEMENT.fullmatch(placement) is not None
        and all(squares_of_rank(rank) == SQUARES_PER_RANK for rank in placement.split("/"))
        and SIDE_TO_MOVE.fullmatch(side_to_move) is not None
        and CASTLING.fullmatch(castling) is not None
        and EN_PASSANT.fullmatch(en_passant) is not None
        and is_number_between(halfmove_clock, 0, MAX_HALFMOVE_CLOCK)
        and is_number_between(fullmove_number, 1, MAX_FULLMOVE_NUMBER)
    )


def parse_position(fen: str) -> chess.Board:
    """Return the position of a FEN, or raise `ValueError` if it is not valid and legal.

    The messages never contain the text received.
    """
    if not has_fen_syntax(fen):
        raise ValueError("not a FEN")
    try:
        board = chess.Board(fen)
    except ValueError:
        raise ValueError("not a FEN") from None
    if not board.is_valid():
        raise ValueError("illegal position")
    return board
