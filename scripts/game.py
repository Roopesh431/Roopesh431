import json
import os
import random
import re
from datetime import datetime, timezone
from pathlib import Path

ROWS = 6
COLS = 7

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "game" / "state.json"
SVG_PATH = ROOT / "assets" / "connect4-board.svg"
README_PATH = ROOT / "README.md"
REPLY_PATH = ROOT / "issue_reply.txt"

EMPTY = 0
VISITOR = 1
AI = 2


def default_state() -> dict:
    return {
        "board": [[EMPTY for _ in range(COLS)] for _ in range(ROWS)],
        "status": "playing",
        "winning_cells": [],
        "stats": {
            "visitor_wins": 0,
            "ai_wins": 0,
            "draws": 0,
            "total_moves": 0,
        },
        "last_move": {
            "player": "Roopesh431",
            "col": None,
            "ai_col": None,
            "message": "Arena reset! Click any column (1-7) below to drop the first Cyan disc.",
        },
        "recent_players": [],
    }


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default_state()


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def sanitize_user(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", (name or "Visitor").strip())
    return cleaned[:30] or "Visitor"


def valid_columns(board: list[list[int]]) -> list[int]:
    return [c for c in range(COLS) if board[0][c] == EMPTY]


def drop_piece(board: list[list[int]], col: int, piece: int) -> int | None:
    if col < 0 or col >= COLS or board[0][col] != EMPTY:
        return None
    for r in range(ROWS - 1, -1, -1):
        if board[r][col] == EMPTY:
            board[r][col] = piece
            return r
    return None


def find_winner(board: list[list[int]], piece: int) -> list[list[int]] | None:
    # Horizontal
    for r in range(ROWS):
        for c in range(COLS - 3):
            if all(board[r][c + i] == piece for i in range(4)):
                return [[r, c + i] for i in range(4)]
    # Vertical
    for r in range(ROWS - 3):
        for c in range(COLS):
            if all(board[r + i][c] == piece for i in range(4)):
                return [[r + i, c] for i in range(4)]
    # Positive diagonal
    for r in range(ROWS - 3):
        for c in range(COLS - 3):
            if all(board[r + i][c + i] == piece for i in range(4)):
                return [[r + i, c + i] for i in range(4)]
    # Negative diagonal
    for r in range(3, ROWS):
        for c in range(COLS - 3):
            if all(board[r - i][c + i] == piece for i in range(4)):
                return [[r - i, c + i] for i in range(4)]
    return None


def _score_window(window: list[int], piece: int) -> int:
    opp = VISITOR if piece == AI else AI
    p_count = window.count(piece)
    o_count = window.count(opp)
    e_count = window.count(EMPTY)

    if p_count == 4:
        return 10000
    if o_count == 4:
        return -10000
    score = 0
    if p_count == 3 and e_count == 1:
        score += 12
    elif p_count == 2 and e_count == 2:
        score += 3
    if o_count == 3 and e_count == 1:
        score -= 16
    elif o_count == 2 and e_count == 2:
        score -= 2
    return score


def score_position(board: list[list[int]], piece: int) -> int:
    score = 0
    center = [board[r][COLS // 2] for r in range(ROWS)]
    score += center.count(piece) * 4

    for r in range(ROWS):
        for c in range(COLS - 3):
            score += _score_window([board[r][c + i] for i in range(4)], piece)
    for r in range(ROWS - 3):
        for c in range(COLS):
            score += _score_window([board[r + i][c] for i in range(4)], piece)
    for r in range(ROWS - 3):
        for c in range(COLS - 3):
            score += _score_window([board[r + i][c + i] for i in range(4)], piece)
    for r in range(3, ROWS):
        for c in range(COLS - 3):
            score += _score_window([board[r - i][c + i] for i in range(4)], piece)
    return score


def minimax(board: list[list[int]], depth: int, alpha: int, beta: int, maximizing: bool) -> tuple[int | None, int]:
    cols = valid_columns(board)
    ai_wins = find_winner(board, AI) is not None
    vis_wins = find_winner(board, VISITOR) is not None

    if depth == 0 or ai_wins or vis_wins or not cols:
        if ai_wins:
            return None, 1000000 + depth
        if vis_wins:
            return None, -1000000 - depth
        if not cols:
            return None, 0
        return None, score_position(board, AI)

    ordered = sorted(cols, key=lambda c: abs(c - COLS // 2))

    if maximizing:
        best_val = -10**9
        best_col = ordered[0]
        for col in ordered:
            copy_b = [row[:] for row in board]
            drop_piece(copy_b, col, AI)
            _, val = minimax(copy_b, depth - 1, alpha, beta, False)
            if val > best_val:
                best_val = val
                best_col = col
            alpha = max(alpha, best_val)
            if alpha >= beta:
                break
        return best_col, best_val

    best_val = 10**9
    best_col = ordered[0]
    for col in ordered:
        copy_b = [row[:] for row in board]
        drop_piece(copy_b, col, VISITOR)
        _, val = minimax(copy_b, depth - 1, alpha, beta, True)
        if val < best_val:
            best_val = val
            best_col = col
        beta = min(beta, best_val)
        if alpha >= beta:
            break
    return best_col, best_val


def pick_ai_column(board: list[list[int]]) -> int | None:
    cols = valid_columns(board)
    if not cols:
        return None
    # Depth 3 keeps AI sharp yet fun/beatable with double-trap setups
    col, _ = minimax(board, 3, -10**9, 10**9, True)
    return col if col is not None else random.choice(cols)


def render_svg(state: dict) -> None:
    board = state["board"]
    status = state["status"]
    win_set = {tuple(cell) for cell in state.get("winning_cells", [])}
    stats = state["stats"]
    last = state["last_move"]

    width, height = 860, 440
    board_x, board_y = 28, 56
    cell = 56
    board_w = COLS * cell + 24
    board_h = ROWS * cell + 24

    status_map = {
        "playing": ("LIVE MATCH · YOUR TURN", "#38bdf8", "rgba(56,189,248,0.16)"),
        "visitor_win": ("VICTORY · VISITORS WIN!", "#34d399", "rgba(52,211,153,0.18)"),
        "ai_win": ("ROOPESH-AI WINS!", "#ff874d", "rgba(255,135,77,0.18)"),
        "draw": ("DRAW · FULL GRID!", "#fbbf24", "rgba(251,191,36,0.18)"),
    }
    badge_text, badge_color, badge_bg = status_map.get(status, status_map["playing"])

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        "<defs>",
        '  <linearGradient id="arenaBg" x1="0%" y1="0%" x2="100%" y2="100%">',
        '    <stop offset="0%" stop-color="#090d16" />',
        '    <stop offset="100%" stop-color="#141826" />',
        "  </linearGradient>",
        '  <linearGradient id="boardPanel" x1="0%" y1="0%" x2="0%" y2="100%">',
        '    <stop offset="0%" stop-color="#17223b" />',
        '    <stop offset="100%" stop-color="#0f172a" />',
        "  </linearGradient>",
        '  <radialGradient id="cyanDisc" cx="35%" cy="30%" r="70%">',
        '    <stop offset="0%" stop-color="#bae6fd" />',
        '    <stop offset="55%" stop-color="#38bdf8" />',
        '    <stop offset="100%" stop-color="#0284c7" />',
        "  </radialGradient>",
        '  <radialGradient id="coralDisc" cx="35%" cy="30%" r="70%">',
        '    <stop offset="0%" stop-color="#fed7aa" />',
        '    <stop offset="55%" stop-color="#ff874d" />',
        '    <stop offset="100%" stop-color="#ea580c" />',
        "  </radialGradient>",
        "</defs>",
        f'<rect width="{width}" height="{height}" rx="20" fill="url(#arenaBg)" stroke="rgba(255,255,255,0.1)" stroke-width="1.5" />',
        '<text x="30" y="34" font-family="Segoe UI, Arial, sans-serif" font-size="16" font-weight="800" fill="#f8fafc">NEON CONNECT-4 ARENA</text>',
        '<text x="236" y="34" font-family="Consolas, monospace" font-size="12" fill="#94a3b8">// PLAY DIRECTLY ON GITHUB README</text>',
        # Column number headers
    ]

    for c in range(COLS):
        cx = board_x + 12 + c * cell + cell // 2
        lines.append(
            f'<text x="{cx}" y="{board_y - 6}" text-anchor="middle" font-family="Consolas, monospace" font-size="12" font-weight="700" fill="#7dd3fc">{c + 1}</text>'
        )

    # Board container
    lines.append(
        f'<rect x="{board_x}" y="{board_y}" width="{board_w}" height="{board_h}" rx="18" fill="url(#boardPanel)" stroke="rgba(56,189,248,0.28)" stroke-width="1.5" />'
    )

    for r in range(ROWS):
        for c in range(COLS):
            cx = board_x + 12 + c * cell + cell // 2
            cy = board_y + 12 + r * cell + cell // 2
            val = board[r][c]
            is_win = (r, c) in win_set

            lines.append(
                f'<circle cx="{cx}" cy="{cy}" r="21" fill="#080b12" stroke="rgba(255,255,255,0.08)" stroke-width="1.5" />'
            )
            if val == VISITOR:
                lines.append(f'<circle cx="{cx}" cy="{cy}" r="19" fill="url(#cyanDisc)" />')
            elif val == AI:
                lines.append(f'<circle cx="{cx}" cy="{cy}" r="19" fill="url(#coralDisc)" />')

            if is_win:
                lines.append(
                    f'<circle cx="{cx}" cy="{cy}" r="22" fill="none" stroke="#fef08a" stroke-width="3">'
                    '<animate attributeName="r" values="20;24;20" dur="1.2s" repeatCount="indefinite" />'
                    "</circle>"
                )

    # Right HUD Panel
    hud_x = board_x + board_w + 24
    hud_w = width - hud_x - 24
    lines.append(
        f'<rect x="{hud_x}" y="{board_y}" width="{hud_w}" height="{board_h}" rx="18" fill="rgba(255,255,255,0.03)" stroke="rgba(255,255,255,0.08)" stroke-width="1.2" />'
    )
    lines.append(
        f'<rect x="{hud_x + 18}" y="{board_y + 18}" width="{hud_w - 36}" height="32" rx="10" fill="{badge_bg}" stroke="{badge_color}" stroke-width="1" />'
    )
    lines.append(
        f'<text x="{hud_x + hud_w // 2}" y="{board_y + 39}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="800" fill="{badge_color}">{badge_text}</text>'
    )

    # Players Legend
    lines.append(f'<circle cx="{hud_x + 30}" cy="{board_y + 80}" r="8" fill="url(#cyanDisc)" />')
    lines.append(
        f'<text x="{hud_x + 46}" y="{board_y + 84}" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#e2e8f0">Visitors (Cyan)</text>'
    )
    lines.append(f'<circle cx="{hud_x + 205}" cy="{board_y + 80}" r="8" fill="url(#coralDisc)" />')
    lines.append(
        f'<text x="{hud_x + 221}" y="{board_y + 84}" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#e2e8f0">Roopesh-AI</text>'
    )

    # Scoreboard Cards
    box_w = (hud_w - 52) // 3
    score_cards = [
        ("VISITOR WINS", stats.get("visitor_wins", 0), "#38bdf8"),
        ("AI WINS", stats.get("ai_wins", 0), "#ff874d"),
        ("DRAWS", stats.get("draws", 0), "#fbbf24"),
    ]
    for idx, (label, val, col) in enumerate(score_cards):
        bx = hud_x + 18 + idx * (box_w + 8)
        by = board_y + 104
        lines.append(
            f'<rect x="{bx}" y="{by}" width="{box_w}" height="68" rx="12" fill="#0d121f" stroke="rgba(255,255,255,0.08)" />'
        )
        lines.append(
            f'<text x="{bx + box_w // 2}" y="{by + 24}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10" font-weight="700" fill="#94a3b8">{label}</text>'
        )
        lines.append(
            f'<text x="{bx + box_w // 2}" y="{by + 53}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="24" font-weight="800" fill="{col}">{val}</text>'
        )

    # Last move & instructions
    lines.append(
        f'<text x="{hud_x + 18}" y="{board_y + 205}" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="700" fill="#ff874d">LAST ACTION</text>'
    )
    safe_player = sanitize_user(last.get("player", "Roopesh431"))
    msg = (last.get("message") or "Drop a disc below!").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    line1 = msg[:46]
    line2 = msg[46:92]
    lines.append(
        f'<text x="{hud_x + 18}" y="{board_y + 226}" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="700" fill="#f8fafc">@{safe_player}</text>'
    )
    lines.append(
        f'<text x="{hud_x + 18}" y="{board_y + 247}" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#cbd5e1">{line1}</text>'
    )
    if line2:
        lines.append(
            f'<text x="{hud_x + 18}" y="{board_y + 265}" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#cbd5e1">{line2}</text>'
        )

    # Bottom tip
    lines.append(
        f'<rect x="{hud_x + 18}" y="{board_y + 292}" width="{hud_w - 36}" height="52" rx="12" fill="rgba(56,189,248,0.08)" stroke="rgba(56,189,248,0.22)" />'
    )
    lines.append(
        f'<text x="{hud_x + 30}" y="{board_y + 314}" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#7dd3fc">How to Play (100% Live via GitHub Actions):</text>'
    )
    lines.append(
        f'<text x="{hud_x + 30}" y="{board_y + 332}" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#cbd5e1">Click any Col [1-7] button below -&gt; Submit issue -&gt; Refresh!</text>'
    )
    lines.append("</svg>")

    SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SVG_PATH.write_text("\n".join(lines), encoding="utf-8")


def update_readme_status(state: dict) -> None:
    if not README_PATH.exists():
        return
    content = README_PATH.read_text(encoding="utf-8")
    start_marker = "<!-- CONNECT4_STATUS_START -->"
    end_marker = "<!-- CONNECT4_STATUS_END -->"
    if start_marker not in content or end_marker not in content:
        return

    recent = state.get("recent_players", [])[:5]
    if recent:
        history_rows = "\n".join(
            f"| `@{p['user']}` | {p['action']} | {p['result']} |"
            for p in recent
        )
        table = (
            "| Player | Move | Outcome |\n"
            "|---|---|---|\n"
            f"{history_rows}"
        )
    else:
        table = "*No moves recorded yet — be the first challenger!*"

    stats = state["stats"]
    block = (
        f"{start_marker}\n"
        f"**Status:** {state['last_move']['message']}  \n"
        f"**Scoreboard:** Visitors `{stats['visitor_wins']}` · Roopesh-AI `{stats['ai_wins']}` · Draws `{stats['draws']}` · Total Moves `{stats['total_moves']}`\n\n"
        f"**Recent Challengers:**\n\n"
        f"{table}\n"
        f"{end_marker}"
    )

    updated = re.sub(
        f"{re.escape(start_marker)}.*?{re.escape(end_marker)}",
        block,
        content,
        flags=re.S,
    )
    README_PATH.write_text(updated, encoding="utf-8")


def process_action(issue_title: str, actor: str) -> str:
    state = load_state()
    player = sanitize_user(actor)
    title = (issue_title or "").strip().lower()

    if "reset" in title:
        stats = state["stats"]
        recent = state.get("recent_players", [])
        state = default_state()
        state["stats"] = stats
        state["recent_players"] = recent
        state["last_move"] = {
            "player": player,
            "col": None,
            "ai_col": None,
            "message": f"@{player} started a brand-new match! Drop a disc in Col 1-7.",
        }
        save_state(state)
        render_svg(state)
        update_readme_status(state)
        return f"🎮 Fresh **Neon Connect-4** match started by @{player}! Return to the [profile README](https://github.com/Roopesh431) and refresh to see the clean board."

    match = re.search(r"([1-7])", title.replace("connect4", ""))
    if not match:
        render_svg(state)
        update_readme_status(state)
        return f"⚠️ Could not read a column (1–7) from `{issue_title}`. Please use one of the buttons on the profile README!"

    col_human = int(match.group(1))
    col = col_human - 1

    # Auto-reset if previous game already finished
    if state["status"] != "playing":
        stats = state["stats"]
        recent = state.get("recent_players", [])
        state = default_state()
        state["stats"] = stats
        state["recent_players"] = recent

    board = state["board"]
    row = drop_piece(board, col, VISITOR)
    if row is None:
        return f"🚫 Column **{col_human}** is already full, @{player}! Pick another column on the [profile README](https://github.com/Roopesh431)."

    state["stats"]["total_moves"] += 1
    win_cells = find_winner(board, VISITOR)

    if win_cells:
        state["status"] = "visitor_win"
        state["winning_cells"] = win_cells
        state["stats"]["visitor_wins"] += 1
        msg = f"Dropped Col {col_human} and WON the match!"
        outcome = "🏆 Visitor Win!"
        ai_col = None
    elif not valid_columns(board):
        state["status"] = "draw"
        state["stats"]["draws"] += 1
        msg = f"Dropped Col {col_human} — board full, Draw!"
        outcome = "🤝 Draw"
        ai_col = None
    else:
        ai_col = pick_ai_column(board)
        if ai_col is not None:
            drop_piece(board, ai_col, AI)
            state["stats"]["total_moves"] += 1
            ai_win = find_winner(board, AI)
            if ai_win:
                state["status"] = "ai_win"
                state["winning_cells"] = ai_win
                state["stats"]["ai_wins"] += 1
                msg = f"@{player} -> Col {col_human}, Roopesh-AI -> Col {ai_col + 1} (AI Wins!)"
                outcome = "🤖 AI Win"
            elif not valid_columns(board):
                state["status"] = "draw"
                state["stats"]["draws"] += 1
                msg = f"@{player} -> Col {col_human}, Roopesh-AI -> Col {ai_col + 1} (Draw!)"
                outcome = "🤝 Draw"
            else:
                msg = f"Dropped Col {col_human}; Roopesh-AI countered in Col {ai_col + 1}."
                outcome = "⚡ In Progress"
        else:
            msg = f"Dropped Col {col_human}."
            outcome = "⚡ In Progress"

    state["last_move"] = {
        "player": player,
        "col": col_human,
        "ai_col": (ai_col + 1) if ai_col is not None else None,
        "message": msg,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    recent = state.get("recent_players", [])
    recent.insert(0, {"user": player, "action": f"Col {col_human}", "result": outcome})
    state["recent_players"] = recent[:5]

    save_state(state)
    render_svg(state)
    update_readme_status(state)
    return f"🎯 Move recorded for **@{player}** in **Column {col_human}**! {msg}\n\n👉 Back to [Roopesh431 Profile](https://github.com/Roopesh431) (refresh to view the updated SVG board)."


def main() -> None:
    issue_title = os.getenv("ISSUE_TITLE", "").strip()
    actor = os.getenv("ISSUE_AUTHOR", "Roopesh431").strip()

    if issue_title:
        reply = process_action(issue_title, actor)
    else:
        # Initial render / manual sync
        state = load_state()
        save_state(state)
        render_svg(state)
        update_readme_status(state)
        reply = "Board rendered."

    REPLY_PATH.write_text(reply, encoding="utf-8")
    print(reply)


if __name__ == "__main__":
    main()
