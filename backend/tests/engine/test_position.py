"""Tests of the validation of positions."""

import chess
import pytest

from checkmate.engine.position import parse_position

AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param(chess.STARTING_FEN, id="start"),
        pytest.param(AFTER_E4, id="after-e4"),
        pytest.param(AFTER_E4.replace("KQkq -", "KQkq e3"), id="en-passant"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w K - 150 9999", id="highest-counters"),
        pytest.param("r3k3/8/8/8/8/8/8/4K2R w Kq - 0 1", id="some-castling-rights"),
        pytest.param("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", id="stalemate"),
    ],
)
def test_legal_positions_are_accepted(fen: str) -> None:
    """TEST-02, TEST-03, TEST-08: a legal position passes, and keeps every field."""
    assert parse_position(fen).fen(en_passant="fen") == fen


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param("", id="empty"),
        pytest.param("8/8/8/8/8/8/8/8 w - - 0", id="five-fields"),
        pytest.param(f"{AFTER_E4} 1", id="seven-fields"),
        pytest.param(AFTER_E4.replace(" b ", "  b "), id="two-spaces"),
        pytest.param(f" {AFTER_E4}", id="leading-space"),
        pytest.param(f"{AFTER_E4} ", id="trailing-space"),
        pytest.param(AFTER_E4.replace(" b ", "\tb "), id="tab"),
        pytest.param(f"{AFTER_E4}\nquit", id="line-break-and-command"),
        pytest.param(f"{AFTER_E4}\n", id="final-line-break"),
        pytest.param(AFTER_E4.replace(" b ", " b\n "), id="line-break-inside"),
        pytest.param(f"{AFTER_E4}\r", id="carriage-return"),
        pytest.param(f"{AFTER_E4}\x00", id="null"),
        pytest.param(AFTER_E4 + "0" * 100, id="too-long"),
        pytest.param("8/8/8/8/8/8/4K2k w - - 0 1", id="seven-ranks"),
        pytest.param("4k3/8/8/8/8/8/8/8/4K3 w - - 0 1", id="nine-ranks"),
        pytest.param("4k4/8/8/8/8/8/8/4K3 w - - 0 1", id="nine-squares"),
        pytest.param("4k2/8/8/8/8/8/8/4K3 w - - 0 1", id="seven-squares"),
        pytest.param("4k3/9/8/8/8/8/8/4K3 w - - 0 1", id="digit-nine"),
        pytest.param("4k3/44/8/8/8/8/8/4K3 w - - 0 1", id="two-digits-together"),
        pytest.param("4x3/8/8/8/8/8/8/4K3 w - - 0 1", id="unknown-piece"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 W - - 0 1", id="side-to-move"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w  - 0 1", id="empty-castling"),
        pytest.param("r3k3/8/8/8/8/8/8/4K2R w qK - 0 1", id="castling-order"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w KK - 0 1", id="castling-repeated"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 w - e4 0 1", id="en-passant-rank"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 w - - -1 1", id="negative-clock"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 w - - 0.5 1", id="clock-not-integer"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w - - 151 200", id="clock-too-high"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w - - 0 10000", id="move-number-too-high"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w - - 0 0", id="move-number-zero"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 w - - \u0660 1", id="arabic-digit"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 w - - 0 \u00b2", id="superscript-digit"),
    ],
)
def test_other_texts_are_rejected(fen: str) -> None:
    """TEST-02, TEST-03, NFR-SEC-01: what is not exactly a FEN is rejected, never repaired."""
    with pytest.raises(ValueError, match=r"^not a FEN$"):
        parse_position(fen)


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param("8/8/8/8/8/8/8/4K3 w - - 0 1", id="no-black-king"),
        pytest.param("4k3/8/8/8/8/8/8/3KK3 w - - 0 1", id="two-white-kings"),
        pytest.param("4k3/8/8/8/8/8/8/4RK2 w - - 0 1", id="opponent-in-check"),
        pytest.param("P3k3/8/8/8/8/8/8/4K3 w - - 0 1", id="pawn-on-last-rank"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 w K - 0 1", id="castling-without-rook"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 b - e3 0 1", id="en-passant-without-pawn"),
    ],
)
def test_illegal_positions_are_rejected(fen: str) -> None:
    """TEST-08: a well-written FEN of an impossible position is rejected."""
    with pytest.raises(ValueError, match=r"^illegal position$"):
        parse_position(fen)


def test_length_limit() -> None:
    """TEST-02: 100 characters are read, and 101 are not."""
    fen = "r1b1k2r/p1p1p1p1/1p1p1p1p/n1n1b1q1/P1P1P1P1/1P1P1P1P/N1B1Q1N1/R1B1K2R w KQkq - 0 "
    longest = fen + "1".rjust(100 - len(fen), "0")

    assert len(longest) == 100
    assert parse_position(longest).fullmove_number == 1
    with pytest.raises(ValueError, match=r"^not a FEN$"):
        parse_position(fen + "1".rjust(101 - len(fen), "0"))
