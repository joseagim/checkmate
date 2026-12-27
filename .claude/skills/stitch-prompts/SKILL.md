---
name: stitch-prompts
description: How to write a Google Stitch prompt for one of CheckMate's screens from docs/requirements.md section 6, so the author can generate, compare and choose designs. Use in plan item 11 or when a screen is redesigned.
---

# Stitch prompts for CheckMate

One prompt per screen. Each prompt must stand alone: Stitch knows nothing about CheckMate.

## Structure of a prompt

1. **Product.** "CheckMate, a web application to learn and improve at chess. Clean and focused; learning comes first; the chessboard is the protagonist."
2. **Screen and purpose.** Name and route from section 6.2, and what the user does there, in one sentence.
3. **Layout.** Desktop first (1280 px and wider), and how it adapts to a phone (360 px).
4. **Content.** Every element of the screen from section 6.2 and its feature in section 5, in order of importance, with realistic sample data (real chess moves, usernames, ratings, evaluations such as `+1.3` or `#3`). Never lorem ipsum.
5. **States.** The ones the screen has: empty, loading, error, finished game, and so on.
6. **Chess specifics.** The board with coordinates, last-move and check highlights, arrows; move lists in figurine notation (`♘f3`); move categories with icon, name and colour together (Brilliant !!, Great !, Best ★, Good ✓, Book 📖, Inaccuracy ?!, Mistake ?, Miss ✗, Blunder ??).
7. **Theme.** Ask for both a light and a dark version.
8. **Style direction.** For the first round, ask each variant for a different direction (for example: calm and minimal; warm, like a wooden club; modern and high contrast). Once the author has chosen, repeat the chosen direction in every prompt.
9. **Constraints.** Accessible contrast; nothing said by colour alone; no brand logos of other chess sites.

## First round

Start with three screens that set the visual language: home (`/`), game against the bot (`/play/:gameId` with the trainer panel) and review (`/review/:gameId`).

## Output

For each screen: its name and route, then the prompt in a code block ready to paste, then two or three points to compare between variants (hierarchy, readability of the board and the marks, how the help is presented).
