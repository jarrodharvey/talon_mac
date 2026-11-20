"""
Scroll search: press up/down one row at a time until OCR finds the target text,
then hand off to the normal pathfinding (navigate_to_word).

Linear press-and-check only - no menu structure detection.
"""

import sys

from talon import Module, actions, app, cron, settings

from . import settings as pathfinding_settings

mod = Module()

mod.setting(
    "scroll_search_interval",
    type=int,
    default=300,
    desc="Milliseconds between presses while scrolling a list looking for text",
)

mod.setting(
    "scroll_search_max_presses",
    type=int,
    default=60,
    desc="Maximum presses while scrolling a list looking for text before giving up",
)

# Consecutive unchanged presses that count as hitting the end of the list
STALL_LIMIT = 2

scroll_job = None
scroll_state = {}


def _gaze_ocr_controller():
    for module_name, module in list(sys.modules.items()):
        if "gaze_ocr" in module_name and hasattr(module, "gaze_ocr_controller"):
            return module.gaze_ocr_controller
    raise RuntimeError("scroll_search: gaze_ocr_controller not found")


def _screen_signature():
    """OCR text of the last scan (no re-scan) plus the cursor position."""
    contents = _gaze_ocr_controller().latest_screen_contents()
    text = "|".join(" ".join(w.text for w in line.words) for line in contents.result.lines)
    cursor = actions.user.find_cursor_flexible()
    if cursor:
        cursor = (round(cursor[0] / 5), round(cursor[1] / 5))
    return (text, cursor)


def _direction_key(direction: str) -> str:
    if settings.get("user.uses_wasd"):
        return {"down": "s", "up": "w"}[direction]
    return {"down": "down", "up": "up"}[direction]


def _finish(found: bool):
    global scroll_job
    scroll_job = None
    state = dict(scroll_state)
    scroll_state.clear()
    actions.user.hud_disable_id("Text panel")
    if found:
        print(f"SCROLL SEARCH: found '{state['target']}' after {state['presses']} presses, handing off to pathfinding")
        # Skip navigate_to_word's disambiguation path: it pins the target to fixed screen
        # coords, which point at a different item once the list scrolls. Without
        # target_coords, navigation re-OCRs the text every step and follows it.
        action_button = settings.get("user.game_action_button") if state["use_configured_action"] else None
        action_count = state["action_count"]
        if action_count is None:
            action_count = int(pathfinding_settings.default_action_button_count)
        actions.user.start_continuous_navigation(
            state["target"],
            settings.get("user.highlight_image"),
            settings.get("user.uses_wasd"),
            None,
            False,
            action_button,
            action_count,
            settings.get("user.default_action_button_interval"),
        )
    else:
        print(f"SCROLL SEARCH: '{state['target']}' not found after {state['presses']} presses")
        app.notify(f"Scroll: '{state['target']}' not found")


def _step():
    global scroll_job
    if not scroll_state:
        return
    s = scroll_state
    actions.key(_direction_key(s["direction"]))
    s["presses"] += 1

    if actions.user.get_text_coordinates(s["target"]):
        _finish(True)
        return

    signature = _screen_signature()
    print(f"SCROLL SEARCH: press {s['presses']} ({s['direction']}) cursor={signature[1]} text={signature[0]}")
    if signature == s["last_signature"]:
        s["stalls"] += 1
    else:
        s["stalls"] = 0
    s["last_signature"] = signature

    if s["stalls"] >= STALL_LIMIT:
        if s["reversed"]:
            print("SCROLL SEARCH: reached both ends of the list")
            _finish(False)
            return
        s["direction"] = "up" if s["direction"] == "down" else "down"
        s["reversed"] = True
        s["stalls"] = 0
        print(f"SCROLL SEARCH: end of list, reversing to {s['direction']}")

    if s["presses"] >= settings.get("user.scroll_search_max_presses"):
        _finish(False)
        return

    scroll_job = cron.after(f"{settings.get('user.scroll_search_interval')}ms", _safe_step)


def _safe_step():
    try:
        _step()
    except Exception:
        actions.user.stop_scroll_to_word()
        raise


@mod.action_class
class ScrollSearchActions:
    def scroll_to_word(word: str, direction: str = "down", use_configured_action: bool = True, action_count: int = None):
        """Press up/down until OCR finds the text, then pathfind to it"""
        global scroll_job
        if direction not in ("down", "up"):
            raise ValueError(f"scroll_to_word: direction must be 'down' or 'up', got {direction!r}")
        actions.user.game_stop()

        raw = word.text if hasattr(word, "text") else str(word)
        target = " ".join(w.capitalize() for w in raw.split())
        scroll_state.clear()
        scroll_state.update({
            "word": word,
            "target": target,
            "direction": direction,
            "use_configured_action": use_configured_action,
            "action_count": action_count,
            "presses": 0,
            "stalls": 0,
            "reversed": False,
            "last_signature": None,
        })

        if actions.user.get_text_coordinates(target):
            _finish(True)
            return

        scroll_state["last_signature"] = _screen_signature()
        print(f"SCROLL SEARCH: '{target}' not on screen, scrolling {direction}")
        actions.user.hud_publish_content(f"Scrolling {direction} for '{target}'", "example", "Scroll search")
        scroll_job = cron.after(f"{settings.get('user.scroll_search_interval')}ms", _safe_step)

    def stop_scroll_to_word():
        """Cancel an in-progress scroll search"""
        global scroll_job
        if scroll_job:
            cron.cancel(scroll_job)
            scroll_job = None
        if scroll_state:
            print("SCROLL SEARCH: stopped")
            scroll_state.clear()
