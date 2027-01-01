from talon import Module, actions, cron, storage, app, ctrl, settings, Context, ui, skia, screen
import numpy as np
from talon.types import Rect
import json
import time
import math
import os
import subprocess
import sys
import random
import re
from datetime import date
from typing import Any
from dataclasses import dataclass
from functools import lru_cache
import pronouncing
import syllables

# Global variables
mouth_open = "no"
mouth_resume_job = None
mouse_dragging = "no"
cron_left_eye_closed = None
cron_right_eye_closed = None
brow_direction = None 
button_presser_job = None
grinding_job = None
conditional_image_job = None
conditional_image_delay_job = None
# State for flash-tolerant conditional image presses (blinking indicators)
FLASH_SAMPLE_MS = 150
# Sightings this soon after a press are the previous screen (game hasn't processed the press yet)
FLASH_STALE_AFTER_PRESS_MS = 250
flash_state = {"active": False}
image_click_job = None
held_button = None
repeat_button_speed = 250
brow_rotate = "no"
mouse_mover_job = None
looking_around = "no"
betterinput_cron_jobs = []
game_scroll_job = None
# Battle auto-progress (runs only while gamepad south is held; see auto_progress_start)
auto_progress_job = None
auto_progress_state = {"last_check": 0.0, "last_press": 0.0, "pending_press_at": None, "pending_total": 0.0, "pending_text": "", "last_seen": 0.0, "settle_count": -1}
AUTO_PROGRESS_TICK_MS = 100
# Number of countdown ring steps in hud_icons/auto_progress_wait_NN.png (see make_progress_frames.sh)
AUTO_PROGRESS_RING_FRAMES = 32
# Keep showing the ring this long after the chat indicator was last seen. It blinks and is only
# sampled every auto_progress_interval, so it can go unseen for >1s even while the box is open.
AUTO_PROGRESS_RING_HOLD_S = 3.0
# The chat indicator blinks/bobs; after it has been unseen this long, re-OCR to check whether the box changed
AUTO_PROGRESS_NEW_BOX_GAP_S = 1.0

_JSON_MISSING = object()


@dataclass
class _UntimedText:
    """Duck-typed stand-in for talon-gaze-ocr's TimestampedText. A zero time range
    makes gaze-ocr take a fresh screenshot instead of using the speech-time one."""
    text: str
    start: float = 0.0
    end: float = 0.0

    def __str__(self):
        return self.text

_BUTTON_PAIR_TO_COMPASS = {
    ("up", "up"): "north",
    ("down", "down"): "south",
    ("left", "left"): "west",
    ("right", "right"): "east",
    ("up", "right"): "northeast", ("right", "up"): "northeast",
    ("down", "right"): "southeast", ("right", "down"): "southeast",
    ("up", "left"): "northwest", ("left", "up"): "northwest",
    ("down", "left"): "southwest", ("left", "down"): "southwest",
}

images_to_click_location = "/Users/jarrod/.talon/user/jarrod/gaming/images_to_click/"

ctx = Context()
ctx.matches = "mode: user.game"

mod = Module()
mod.mode("game", desc="Mode for playing games")

mod.list("geforce_games", "Games that are supported by GeForce Now")
mod.list("cardinal_direction", "Match compass directions to arrows")
mod.list("wasd_arrows", "Arrows for the wasd movement letters")

mod.tag("user_arrows", "Arrows for gaming")
mod.tag("cardinal_directions", "Cardinal directions")
mod.tag("wasd_directions", "Cardinal directions")
mod.tag("wasd_directions_3d", "Cardinal directions")
mod.tag("boxes_gaming", "Used for boxes in gaming")
mod.tag("ocr_click_button", "Used for holding down a button that enables clicking on dictated text")
mod.tag("ocr_disambiguation_require_choose", "OCR disambiguation overlay only accepts 'choose <n>', not a bare number")
mod.tag("ocr_pathfinding_button", "Used for holding down a button that enables pathfinding navigation to dictated text")
mod.tag("8bitdo_selite", "Used for 8bitdo selite controller")
mod.tag("8bitdo_wasd", "Used for 8bitdo selite controller")
mod.tag("8bitdo_wasd_diagonal", "Used for 8bitdo selite controller")
mod.tag("8bitdo_wasd_actual_diagonal", "Used for 8bitdo selite controller")
mod.tag("8bitdo_diagonal", "Used for 8bitdo selite controller")
mod.tag("8bitdo_rmb_compass", "8bitdo selite controller mapped to RMB compass movement (Wasteland 3 style)")
mod.tag("8bitdo_3d_movement", "Used for 8bitdo selite controller")
mod.tag("8bitdo_3d_staggered", "Used for 8bitdo selite controller")
mod.tag("wasd_directions_3d_staggered", "Used for 8bitdo selite controller")
mod.tag("pathfinding_cubes", "Tag for games that support cubes pathfinding navigation")
mod.tag("panning", "Tag for panning the camera in RTS style games")
mod.tag("pan_camera", "Arrow-key camera panning with timed pulses, including diagonals (next/socks/now/swish)")

mod.setting(
    "gamepad_east_enabled",
    type=bool,
    default=True,
    desc="If false, the gamepad east button does nothing (no button_interval.json action on press, no game_stop on release)"
)

mod.setting(
    "travel_distance",
    type=int,
    default=7,
    desc="Controls the speed at which a character moves in a game"
)

mod.setting(
    "mouth_open_resume_delay",
    type=int,
    default=400,
    desc="Milliseconds the mouth must stay closed before eye tracking resumes. Debounces flickery jaw_open detection"
)

mod.setting(
    "arrow_hold_time",
    type=float,
    default=0.0,
    desc="Seconds user.walk holds an arrow key down (user_arrows tag). 0 = plain tap. Games that pan only while a key is held (e.g. Shadowrun) need > 0"
)

mod.setting(
    "keep_tracker_on_ocr",
    type=bool,
    default=False,
    desc="Keep the eye tracker on when using OCR click/pathfinding"
)

mod.setting(
    "click_settle_delay",
    type=int,
    default=0,
    desc="ms to wait after the cursor reaches an OCR click target before super-clicking, so the game registers the hover (RPG Maker / streamed games need ~300)"
)

mod.setting(
    "ocr_disambiguation_require_choose",
    type=bool,
    default=False,
    desc="If true, the OCR disambiguation overlay only accepts 'choose <n>'; a bare number goes to the game's own rules (e.g. number-key hotbars)"
)

# Separate context so this tag can't clobber the OCR tags kept in ctx.tags
require_choose_ctx = Context()

mod.setting(
    "ocr_release_advance_image",
    type=str,
    default="",
    desc="Image template that gates dialogue auto-advance after releasing the OCR button (R1). Empty = disabled."
)

mod.setting(
    "ocr_release_advance_button",
    type=str,
    default="return",
    desc="Key pressed to advance dialogue while ocr_release_advance_image is on screen"
)

mod.setting(
    "ocr_release_advance_interval",
    type=int,
    default=5000,
    desc="Milliseconds between image checks for OCR-release dialogue auto-advance"
)

mod.setting(
    "forward_button",
    type=str,
    default="w",
    desc="The forward button in a video game"
)

mod.setting(
    "centre_camera_method",
    type=str,
    default="c",
    desc="How to centre the camera in a 3D game. Either a single key (e.g. 'c', 'space') or a special value: 'double_rmb', 'rmb', 'lmb'."
)

mod.setting(
    "mouse_movement_speed",
    type=int,
    default=1000,
    desc="Controls the speed at which the mouse moves"
)

mod.setting(
    "mouse_movement_distance",
    type=int,
    default=1000,
    desc="Controls the distance at which the mouse moves"
)

mod.setting(
    "super_click_duration",
    type=int,
    default=0.5,
    desc="Duration of a super click"
)

mod.setting(
    "uses_pathfinding",
    type=bool,
    default=False,
    desc="Use pathfinding navigation instead of mouse clicking for OCR button"
)

mod.setting(
    "grid_unit_width",
    type=int,
    default=0,
    desc="Width of one grid square for discrete grid navigation (0 = disabled)"
)

mod.setting(
    "grid_unit_height",
    type=int,
    default=0,
    desc="Height of one grid square for discrete grid navigation (0 = disabled)"
)

mod.setting(
    "grid_key_hold_time",
    type=int,
    default=200,
    desc="How long to hold each key during grid navigation (milliseconds)"
)

mod.setting(
    "grid_key_interval",
    type=int,
    default=50,
    desc="Delay between grid key presses (milliseconds)"
)

mod.setting(
    "auto_progress_images",
    type=str,
    default="",
    desc="Comma-separated images_to_click templates that must ALL be on screen to auto-press auto_progress_button. Empty = disabled."
)

mod.setting(
    "image_color_tolerance",
    type=int,
    default=-1,
    desc="If >= 0, image_appeared_on_screen also requires each template match's colours to be within this "
         "mean absolute RGB difference (0-255) of the template. -1 = disabled (shape-only matching)."
)

mod.setting(
    "click_image_color_tolerance",
    type=int,
    default=-1,
    desc="Like image_color_tolerance, but for user.click_image: if >= 0, a match is only clicked when its "
         "colours are within this mean absolute RGB difference (0-255) of the template. -1 = disabled."
)

mod.setting(
    "auto_progress_button",
    type=str,
    default="",
    desc="Key pressed when all auto_progress_images are on screen"
)

mod.setting(
    "auto_progress_regions",
    type=str,
    default="",
    desc="Optional per-image search regions, ';'-separated in the same order as auto_progress_images. "
         "Each is 'x,y,w,h' as fractions (0-1) of the active window rect; an empty entry = whole window. Empty = whole window for all."
)

mod.setting(
    "auto_progress_interval",
    type=int,
    default=400,
    desc="Milliseconds between auto-progress image checks"
)

mod.setting(
    "ms_per_word",
    type=int,
    default=0,
    desc="If > 0, auto-progress OCRs the text when a box appears and waits words * ms_per_word before pressing. 0 = press immediately."
)

mod.setting(
    "ms_per_syllable",
    type=int,
    default=0,
    desc="If > 0, takes precedence over ms_per_word: auto-progress waits syllables * ms_per_syllable before pressing."
)

mod.setting(
    "auto_progress_text_region",
    type=str,
    default="",
    desc="Optional 'x,y,w,h' window-fraction rect to OCR for ms_per_word. Empty = whole game content area."
)

mod.setting(
    "auto_progress_cooldown",
    type=int,
    default=800,
    desc="Milliseconds after an auto-progress press before checking again"
)

mod.setting(
    "click_image_move_to_corner",
    type=bool,
    default=True,
    desc="If true, user.click_image moves the cursor to the top-left corner (0,0) before template matching so it can't obscure the image."
)

def _mouth_resume():
    global mouth_open, mouth_resume_job
    mouth_resume_job = None
    mouth_open = "no"
    print("mouth closed: resuming eye tracking")
    actions.tracking.control_toggle(True)

@mod.scope
def eye_tracker_active():
    if actions.tracking.control_enabled():
        return {"eye_tracker_active": "yes"}
    else:
        return {"eye_tracker_active": "no"}

def str_to_bool(s):
    # Converts a string to a boolean. 
    # Assumes 'true', 'yes', '1' are True, and 'false', 'no', '0' are False.
    # Case-insensitive comparison.
    if s.lower() in ('true', 'yes', '1'):
        return True
    elif s.lower() in ('false', 'no', '0'):
        return False
    else:
        raise ValueError("Cannot convert string to boolean: " + s)
    
def parse_auto_progress_regions(regions_str: str, count: int, window_rect) -> list:
    """Turn 'x,y,w,h;...' window fractions into screen Rects, one per image (empty entry = whole window)"""
    if not regions_str.strip():
        return [window_rect] * count
    entries = regions_str.split(";")
    if len(entries) != count:
        raise ValueError(f"auto_progress_regions has {len(entries)} entries but auto_progress_images has {count}: {regions_str!r}")
    rects = []
    for entry in entries:
        if not entry.strip():
            rects.append(window_rect)
            continue
        parts = [p.strip() for p in entry.split(",")]
        if len(parts) != 4:
            raise ValueError(f"auto_progress_regions entry {entry!r} must be 'x,y,w,h'")
        fx, fy, fw, fh = (float(p) for p in parts)
        if not all(0 <= v <= 1 for v in (fx, fy, fw, fh)) or fx + fw > 1.0001 or fy + fh > 1.0001:
            raise ValueError(f"auto_progress_regions entry {entry!r} must be fractions within the window (0-1)")
        rects.append(Rect(
            window_rect.x + fx * window_rect.width,
            window_rect.y + fy * window_rect.height,
            fw * window_rect.width,
            fh * window_rect.height,
        ))
    return rects

def auto_progress_text_words() -> list:
    """OCR the auto_progress_text_region (or the whole game content area) and return its words"""
    region_str = settings.get("user.auto_progress_text_region")
    if not region_str.strip():
        return actions.user.ocr_words_in_region(None)
    region = parse_auto_progress_regions(region_str, 1, ui.active_window().rect)[0]
    return actions.user.ocr_words_in_region(region)

@lru_cache(maxsize=4096)
def word_syllables(word: str) -> tuple:
    """(syllable count, source) for one OCR word: CMU dictionary if known, else heuristic estimate.
    Words with no letters (e.g. "2/3", dashes) count 0."""
    w = re.sub(r"[^a-z']", "", word.lower()).strip("'")
    if not w:
        return 0, "skip"
    phones = pronouncing.phones_for_word(w)
    if phones:
        return pronouncing.syllable_count(phones[0]), "cmu"
    return max(1, syllables.estimate(w)), "est"

def count_syllables(words: list) -> int:
    return sum(word_syllables(w)[0] for w in words)

def auto_progress_timing_enabled() -> bool:
    return settings.get("user.ms_per_syllable") > 0 or settings.get("user.ms_per_word") > 0

def auto_progress_delay_ms(words: list) -> tuple:
    """(delay_ms, description) for a box's words: syllables * ms_per_syllable if set, else words * ms_per_word"""
    ms_per_syllable = settings.get("user.ms_per_syllable")
    if ms_per_syllable > 0:
        n = count_syllables(words)
        return n * ms_per_syllable, f"{n} syllables ({len(words)} words) x {ms_per_syllable}ms"
    ms_per_word = settings.get("user.ms_per_word")
    return len(words) * ms_per_word, f"{len(words)} words x {ms_per_word}ms"

_template_rgb_cache = {}

def _template_rgb(template_path: str):
    """Template pixels as float RGB (alpha dropped), loaded once per path"""
    if template_path not in _template_rgb_cache:
        _template_rgb_cache[template_path] = np.array(skia.Image.load(template_path))[..., :3].astype(float)
    return _template_rgb_cache[template_path]

def image_color_diff(template_path: str, match_rect) -> float:
    """Mean absolute RGB difference (0-255) between the template and the screen under match_rect"""
    tmpl = _template_rgb(template_path)
    cap = np.array(screen.capture(match_rect.x, match_rect.y, match_rect.width, match_rect.height, retina=True))[..., :3].astype(float)
    th, tw = tmpl.shape[:2]
    if cap.shape[:2] != (th, tw):
        rows = (np.arange(th) * cap.shape[0] / th).astype(int)
        cols = (np.arange(tw) * cap.shape[1] / tw).astype(int)
        cap = cap[rows][:, cols]
    return float(np.abs(cap - tmpl).mean())

def find_image_matches(image: str, region=None, tolerance: int = None) -> list:
    """Template matches for an images_to_click image; with a colour tolerance >= 0 (default
    image_color_tolerance), matches whose colours differ too much from the template are dropped"""
    path = f"{images_to_click_location}{image}"
    matches = actions.user.mouse_helper_find_template_relative(path, 0, 0, region)
    if tolerance is None:
        tolerance = settings.get("user.image_color_tolerance")
    if tolerance < 0:
        return matches
    return [m for m in matches if image_color_diff(path, m) <= tolerance]

def split_auto_progress_images(images: str) -> list:
    return [i.strip() for i in images.split(",") if i.strip()]

CLICK_IMAGE_LAST_KEY = "user.click_image_last_match"
CLICK_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")

def resolve_click_image_candidates(spec: str) -> tuple:
    """Expand a click_image spec into (candidates, folder). A comma list keeps its written order;
    a folder ("name/") yields its images sorted by filename with the folder's last successful
    match first; anything else is a single image. folder is None unless spec is a folder."""
    spec = spec.strip()
    if "," in spec:
        return split_auto_progress_images(spec), None
    folder = spec.rstrip("/")
    folder_path = os.path.join(images_to_click_location, folder)
    if not (spec.endswith("/") or os.path.isdir(folder_path)):
        return [spec], None
    if not os.path.isdir(folder_path):
        raise FileNotFoundError(f"click_image folder not found: {folder_path}")
    files = sorted(f for f in os.listdir(folder_path) if f.lower().endswith(CLICK_IMAGE_EXTENSIONS))
    if not files:
        raise FileNotFoundError(f"click_image folder has no images: {folder_path}")
    last = storage.get(CLICK_IMAGE_LAST_KEY, {}).get(folder)
    if last in files:
        files.remove(last)
        files.insert(0, last)
    return [f"{folder}/{f}" for f in files], folder

def remember_click_image_match(folder: str, candidate: str):
    """Store the file that matched in a click_image folder so it is tried first next time"""
    filename = candidate.split("/")[-1]
    last = storage.get(CLICK_IMAGE_LAST_KEY, {})
    if last.get(folder) != filename:
        storage.set(CLICK_IMAGE_LAST_KEY, {**last, folder: filename})

def auto_progress_yielding() -> bool:
    """True while other automation is running, so auto-progress skips its checks"""
    return bool(grinding_job or conditional_image_job or conditional_image_delay_job or button_presser_job
                or flash_state.get("active") or actions.user.pathfinding_navigation_active())

def reset_auto_progress_countdown():
    """Forget any pending ms_per_word/ms_per_syllable countdown so the next box starts its own timer"""
    auto_progress_state["pending_press_at"] = None
    auto_progress_state["pending_total"] = 0.0
    auto_progress_state["pending_text"] = ""
    auto_progress_state["last_seen"] = 0.0
    auto_progress_state["settle_count"] = -1

AUTO_PROGRESS_HUD_ICON_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "hud_icons"))
auto_progress_hud_state = None
# talon_hud caches images by name for the life of the process; a per-load suffix means saving
# this file re-reads the PNGs (e.g. after re-running hud_icons/make_progress_frames.sh)
_AUTO_PROGRESS_ICON_LOAD_ID = int(time.time())

def auto_progress_hud_image(state: str) -> str:
    """Register auto_progress_{state}.png (+ @2x) in the HUD theme so retina screens get the
    @2x file (talon_hud only resolves @2x variants for registered names, not file paths).
    Returns the registered image name."""
    name = f"{AUTO_PROGRESS_HUD_ICON_DIR}/auto_progress_{state}#{_AUTO_PROGRESS_ICON_LOAD_ID}"
    theme = actions.user.hud_get_theme()
    # Re-check every time: switching HUD theme creates a new theme without our images
    if theme.get_image(name) is None:
        base = os.path.join(AUTO_PROGRESS_HUD_ICON_DIR, f"auto_progress_{state}")
        theme.register_image(name, skia.Image.load(f"{base}.png"))
        if os.path.isfile(f"{base}@2x.png"):
            theme.register_image(f"{name}@2x", skia.Image.load(f"{base}@2x.png"))
    return name

def set_auto_progress_hud(state):
    """Show auto-progress state (active/paused/wait_NN) on the HUD status bar; None removes the icon"""
    global auto_progress_hud_state
    if state == auto_progress_hud_state:
        return
    auto_progress_hud_state = state
    print(f"auto_progress hud: {state}")
    if state is None:
        actions.user.hud_remove_status_icon("auto_progress")
        return
    icon = actions.user.hud_create_status_icon(
        "auto_progress",
        auto_progress_hud_image(state),
        f"AP {state}",
        f"Auto-progress {state}",
    )
    actions.user.hud_publish_status_icon("auto_progress", icon)

def current_auto_progress_hud_state():
    # No icon at all for games that don't use auto-progress (None removes it)
    if not settings.get("user.auto_progress_images"):
        return None
    if auto_progress_yielding():
        return "paused"
    pending_at = auto_progress_state["pending_press_at"]
    now = time.monotonic()
    # ms_per_word/ms_per_syllable countdown: show a ring filling up until the press, while the box is still on screen
    if pending_at is not None and now - auto_progress_state["last_seen"] <= AUTO_PROGRESS_RING_HOLD_S:
        total = auto_progress_state["pending_total"]
        fraction = 1.0 if total <= 0 else 1.0 - (pending_at - now) / total
        frame = max(0, min(AUTO_PROGRESS_RING_FRAMES, int(fraction * AUTO_PROGRESS_RING_FRAMES)))
        return f"wait_{frame:02d}"
    return "active"

def auto_progress_tick():
    """Cron tick: press auto_progress_button if every auto_progress_image is in its region of the active window"""
    try:
        set_auto_progress_hud(current_auto_progress_hud_state())
        images = settings.get("user.auto_progress_images")
        if not images:
            return
        now = time.monotonic()
        if now - auto_progress_state["last_check"] < settings.get("user.auto_progress_interval") / 1000:
            return
        if now - auto_progress_state["last_press"] < settings.get("user.auto_progress_cooldown") / 1000:
            return
        auto_progress_state["last_check"] = now
        # Yield to other automation so presses never stack
        if auto_progress_yielding():
            return
        image_list = split_auto_progress_images(images)
        regions = parse_auto_progress_regions(
            settings.get("user.auto_progress_regions"), len(image_list), ui.active_window().rect)
        for image, region in zip(image_list, regions):
            if not actions.user.image_appeared_on_screen(image, region):
                return
        if auto_progress_timing_enabled():
            seen_gap = time.monotonic() - auto_progress_state["last_seen"]
            auto_progress_state["last_seen"] = time.monotonic()
            if auto_progress_state["pending_press_at"] is None or seen_gap > AUTO_PROGRESS_NEW_BOX_GAP_S:
                words = auto_progress_text_words()
                text = " ".join(words)
                # Same text after a gap = indicator flicker on the same box; keep its timer.
                # Different text = a new box (e.g. the old one was closed manually); restart.
                if auto_progress_state["pending_press_at"] is None or text != auto_progress_state["pending_text"]:
                    # The chat indicator appears before the box's text has finished drawing (e.g. right
                    # after picking a dialogue option), so an early OCR sees only the speaker name or
                    # nothing. Only start the timer once two consecutive reads give the same non-zero
                    # word count (counts, not text, so OCR jitter like "2 3" vs "2/3" still settles).
                    if not words or len(words) != auto_progress_state["settle_count"]:
                        auto_progress_state["settle_count"] = len(words)
                        print(f"auto_progress: text settling ({len(words)} words): {text}")
                        return
                    delay_ms, desc = auto_progress_delay_ms(words)
                    auto_progress_state["pending_press_at"] = time.monotonic() + delay_ms / 1000
                    auto_progress_state["pending_total"] = delay_ms / 1000
                    auto_progress_state["pending_text"] = text
                    print(f"auto_progress: {desc} -> waiting {delay_ms}ms: {text}")
                    set_auto_progress_hud(current_auto_progress_hud_state())
                    return
            if time.monotonic() < auto_progress_state["pending_press_at"]:
                return
            auto_progress_state["pending_press_at"] = None
        button = settings.get("user.auto_progress_button")
        actions.key(button)
        auto_progress_state["last_press"] = time.monotonic()
        auto_progress_state["settle_count"] = -1
        print(f"auto_progress: all of [{images}] visible, pressed {button}")
        set_auto_progress_hud(current_auto_progress_hud_state())
    except Exception as e:
        print(f"auto_progress_tick error: {e!r}")
        raise

@mod.action_class
class Actions:
    def set_repeat_button(button: str, interval: float):
        """Populate button_interval.json with the button and interval"""
        file_path = os.path.expanduser('~/.talon/user/jarrod/gaming/helpers/button_interval.json')
        data = {
            "button": button,
            "interval": interval,
            "action_type": "key",
            "key_hold": settings.get("key_hold", 0),
        }
        with open(file_path, 'w') as json_file:
            json.dump(data, json_file, indent=4)
        print(f"Updated {file_path} with key: {button} every {interval} seconds (hold: {data['key_hold']}ms)")

    def set_repeat_image(image_name: str, interval: float):
        """Populate button_interval.json with the image and interval"""
        file_path = os.path.expanduser('~/.talon/user/jarrod/gaming/helpers/button_interval.json')
        data = {
            "button": image_name,
            "interval": interval,
            "action_type": "image",
        }
        with open(file_path, 'w') as json_file:
            json.dump(data, json_file, indent=4)
        print(f"Updated {file_path} with image: {image_name} every {interval} seconds")
    def set_single_press_button(button: str):
        """Populate button_interval.json so gamepad east taps this key once per press (no repeat)"""
        file_path = os.path.expanduser('~/.talon/user/jarrod/gaming/helpers/button_interval.json')
        data = {
            "button": button,
            "interval": 0,
            "action_type": "single_press",
            "key_hold": 0,
        }
        with open(file_path, 'w') as json_file:
            json.dump(data, json_file, indent=4)
        print(f"Updated {file_path} for single-press of {button}")
    def set_hold_button(button: str):
        """Populate button_interval.json so gamepad east HOLDS this key down until released"""
        file_path = os.path.expanduser('~/.talon/user/jarrod/gaming/helpers/button_interval.json')
        data = {
            "button": button,
            "interval": 0,
            "action_type": "hold",
            "key_hold": 0,
        }
        with open(file_path, 'w') as json_file:
            json.dump(data, json_file, indent=4)
        print(f"Updated {file_path} for hold of {button}")
    def set_grinding_button(action_button: str, interval: int, battle_image: str, dir_hold: int = 0, victory_image: str = ""):
        """Populate button_interval.json so gamepad east grinds (see start_grinding) while held"""
        file_path = os.path.expanduser('~/.talon/user/jarrod/gaming/helpers/button_interval.json')
        data = {
            "button": action_button,
            "interval": interval,
            "action_type": "grinding",
            "key_hold": settings.get("key_hold", 0),
            "uses_wasd": int(settings.get("user.uses_wasd")),
            "battle_image": battle_image,
            "dir_hold": dir_hold,
            "victory_image": victory_image,
        }
        with open(file_path, 'w') as json_file:
            json.dump(data, json_file, indent=4)
        print(f"Updated {file_path} for grinding with {action_button} every {interval}ms (battle image: {battle_image})")
    def game_stop():
        """Stop gaming mode actions"""
        global button_presser_job
        global grinding_job
        global mouse_mover_job
        global conditional_image_job
        global conditional_image_delay_job
        global image_click_job
        global held_button

        if held_button:
            actions.key(f"{held_button}:up")
            held_button = None

        actions.key("left:up")
        actions.key("right:up")
        actions.key("up:up")
        actions.key("down:up")
        actions.key("u:up")
        actions.key("z:up")
        actions.key("x:up")
        actions.key("w:up")
        actions.key("a:up")
        actions.key("s:up")
        actions.key("d:up")
        actions.key("q:up")
        actions.key("0:up")
        actions.key("e:up")
        actions.key("alt:up")
        actions.key("x:up")
        actions.key("tab:up")
        actions.key("ctrl:up")
        actions.user.stop_keypress()
        actions.user.stop_image_click()
        actions.user.set_global_variable("mouth_open", "no")
        actions.user.set_global_variable("brow_rotate", "no")
        actions.user.hud_disable_id('Text panel')
        actions.user.flex_grid_boxes_toggle(0)
        actions.user.noise_stop("right")
        actions.user.noise_stop("left")
        actions.user.noise_stop("up")
        actions.user.noise_stop("down")
        actions.user.stop_left_eye_closed_cron("left")
        actions.user.stop_right_eye_closed_cron("right")
        cron.cancel(mouse_mover_job)
        mouse_mover_job = None
        cron.cancel(button_presser_job)
        button_presser_job = None
        cron.cancel(grinding_job)
        grinding_job = None
        cron.cancel(conditional_image_job)
        conditional_image_job = None
        cron.cancel(conditional_image_delay_job)
        conditional_image_delay_job = None
        flash_state["active"] = False
        # Abort any ms_per_word countdown so its remaining time isn't carried into the next box
        reset_auto_progress_countdown()
        set_auto_progress_hud(current_auto_progress_hud_state())
        actions.user.betterinput_cron_cancel()
        actions.user.stop_continuous_navigation()
        actions.user.stop_scroll_to_word()
        actions.user.rmb_compass_stop()
        actions.user.stop_cursor_scan()
        actions.user.game_scroll_stop()
    def get_value_from_json_file(file_path: str, key: str, default: Any = _JSON_MISSING) -> Any:
        """Get the value of a key from a JSON file, supporting optional defaults"""
        with open(file_path) as json_file:
            data = json.load(json_file)

        if key in data:
            return data[key]
        if default is not _JSON_MISSING:
            return default
        raise KeyError(f"Key '{key}' not found in {file_path}")
    def game_tracker_on():
        """Turns on the eye tracker"""
        actions.tracking.control_toggle(True)
        #time.sleep(1)
        eye_tracker_active.update()
    def game_tracker_off(): 
        """Turns off the eye tracker"""
        actions.tracking.control_toggle(False)
        #time.sleep(1)
        eye_tracker_active.update()
    def eye_tracker_on():
        """Turns on the eye tracker"""
        actions.tracking.control_toggle(True)
    def eye_tracker_off(): 
        """Turns off the eye tracker"""
        actions.tracking.control_toggle(False)
    def mouth_open_start():
        """Mouth opened: pause eye tracking (cancels any pending resume)"""
        global mouth_open, mouth_resume_job
        if mouth_resume_job:
            cron.cancel(mouth_resume_job)
            mouth_resume_job = None
        if mouth_open == "yes":
            return
        print("mouth open: pausing eye tracking")
        mouth_open = "yes"
        actions.tracking.control_toggle(False)
    def mouth_open_stop():
        """Mouth closed: resume eye tracking once it has stayed closed for user.mouth_open_resume_delay ms"""
        global mouth_resume_job
        if mouth_resume_job:
            cron.cancel(mouth_resume_job)
        mouth_resume_job = cron.after(f"{settings.get('user.mouth_open_resume_delay')}ms", _mouth_resume)
    def walk(arrow_dir: str):
        """Walk in a direction: tap the key, or hold it for user.arrow_hold_time seconds"""
        hold_time = settings.get("user.arrow_hold_time")
        if hold_time > 0:
            actions.key(f"{arrow_dir}:down")
            time.sleep(hold_time)
            actions.key(f"{arrow_dir}:up")
        else:
            actions.key(f"{arrow_dir}")
        time.sleep(0.3)
    def diagonal(dir1: str, dir2: str, held_time: float = 0, hold: str = False, stop_self: bool = True, rmb: bool = False):
        """Travel diagonally in a game. If rmb=True, drive RMB compass movement instead of keys."""
        print(f"DIAGONAL START: {dir1}, {dir2}, held_time={held_time}, hold={hold}, stop_self={stop_self}, rmb={rmb}")
        if stop_self:
            # Check if gamepad movement was active before calling game_stop
            gamepad_was_active = button_presser_job is not None
            print(f"DIAGONAL: gamepad_was_active={gamepad_was_active}")
            actions.user.game_stop()

            # Only add delay when transitioning FROM gamepad movement
            if gamepad_was_active:
                time.sleep(0.15)  # 150ms buffer for gamepad→voice transition (was 50ms)
                print("Gamepad→voice transition: added 150ms stabilization delay")
        hold = str_to_bool(hold)
        if rmb:
            direction = _BUTTON_PAIR_TO_COMPASS.get((dir1, dir2))
            if direction is None:
                print(f"DIAGONAL: no compass mapping for ({dir1}, {dir2}); skipping rmb tick")
                return
            # rmb_compass_move handles cursor placement, RMB:down, sleep, RMB:up
            # using the same held_time * 0.1 * travel_distance formula as keys mode.
            # clear_other=False: repeat_diagonal_with_cron already called game_stop()
            # before setting up this cron; calling it again from inside a tick would
            # cancel button_presser_job and stop the cron.
            # Camera-follow: hand dir1/dir2 to rmb_compass_move as camera_keys so
            # it can hold them for user.rmb_camera_follow_ratio of the RMB burst
            # (needed in Wasteland 3 because the camera doesn't track short RMB
            # bursts on its own). dir1/dir2 are already arrow-key names per
            # _BUTTON_PAIR_TO_COMPASS; dedupe cardinals.
            camera_keys = [dir1] if dir1 == dir2 else [dir1, dir2]
            print(f"DIAGONAL: rmb pulse to {direction} for {held_time} units (camera keys: {camera_keys})")
            actions.user.rmb_compass_move(direction, held_time, False, camera_keys)
            if hold == False and stop_self:
                print("DIAGONAL: calling game_stop() because hold=False and stop_self=True")
                actions.user.game_stop()
            print("DIAGONAL END")
            return
        # The higher the hold_time_modifier, the faster the diagonal movement
        hold_time_modifier = 0.1 * settings.get("user.travel_distance")
        print(f"DIAGONAL: pressing {dir1}:down and {dir2}:down")
        actions.key(f"{dir1}:down")
        actions.key(f"{dir2}:down")
        sleep_time = held_time * hold_time_modifier
        print(f"DIAGONAL: sleeping for {sleep_time} seconds")
        time.sleep(sleep_time)
        if hold == False and stop_self:
            print("DIAGONAL: calling game_stop() because hold=False and stop_self=True")
            actions.user.game_stop()
        if stop_self == False:
            print(f"DIAGONAL: releasing {dir1}:up and {dir2}:up")
            actions.key(f"{dir1}:up")
            actions.key(f"{dir2}:up")
        print("DIAGONAL END")
        return
    def conditional_click():
        """Navigate to mouse if pathfinding enabled, otherwise click"""
        uses_pathfinding = settings.get("user.uses_pathfinding")
        grid_width = settings.get("user.grid_unit_width")
        grid_height = settings.get("user.grid_unit_height")

        print(f"conditional_click: uses_pathfinding={uses_pathfinding}, grid_units={grid_width}x{grid_height}")

        if uses_pathfinding:
            # Check if grid navigation is configured
            if grid_width and grid_height and grid_width > 0 and grid_height > 0:
                # Grid mode - discrete navigation, no camera drift!
                print("Triggering discrete grid navigation")
                actions.user.navigate_to_mouse_grid()
            else:
                # Continuous pathfinding mode - navigate game cursor to mouse position
                print("Triggering continuous mouse-following pathfinding navigation")
                actions.user.navigate_to_mouse_position()
        else:
            # Mouse click mode - original behavior
            print(f"Using click mode (mouse_dragging={mouse_dragging})")
            if mouse_dragging == "no":
                actions.user.super_click()
            else:
                actions.user.mouse_button_down(0)
    def super_click():
        """Click the mouse"""
        ctrl.mouse_click(button=0, down=True)
        time.sleep(settings.get("user.super_click_duration"))
        ctrl.mouse_click(button=0, up=True)
    def mouse_button_down(button: int):
        """Press down a mouse button"""
        ctrl.mouse_click(button=button, down=True)
    def mouse_button_up(button: int):
        """Release a mouse button"""
        ctrl.mouse_click(button=button, up=True)
    def drag_to_text(text: str):
        """Hold left mouse at current position, find text via OCR, drag to it, and release"""
        target = actions.user.get_text_coordinates(text)
        if target is None:
            app.notify(f"drag_to_text: text '{text}' not found")
            return

        target_x, target_y = target
        print(f"drag_to_text: dragging to '{text}' at ({target_x}, {target_y})")

        try:
            ctrl.mouse_click(button=0, down=True)
            time.sleep(0.1)
            ctrl.mouse_move(target_x, target_y)
            time.sleep(0.1)
        finally:
            ctrl.mouse_click(button=0, up=True)
    def click_image(image_name: str):
        """Clicks on an image and notifies if the click fails. image_name can be:
        - one image: "exit.png"
        - a comma list, tried in the written order: "continue.png, ok.png"
        - a folder in images_to_click, ending in "/": "shadowrun_exit/". Its images are tried
          with the last one that matched first, then the rest sorted by filename.
        Waits 1s before template matching (lets menus opened by a preceding key press
        settle) and 1s after clicking (also on failure), so calls can be chained without
        explicit sleeps."""
        actions.sleep("1s")
        try:
            candidates, folder = resolve_click_image_candidates(image_name)
            # Move cursor away so it doesn't obscure template matching detection
            if settings.get("user.click_image_move_to_corner"):
                actions.mouse_move(0, 0)
                time.sleep(0.2)
            hit = None
            for candidate in candidates:
                matches = find_image_matches(candidate, tolerance=settings.get("user.click_image_color_tolerance"))
                if matches:
                    hit = (candidate, matches[0])
                    break
                print(f"click_image: no match for {candidate}")
            if hit is None:
                tried = f" (tried {len(candidates)}: {', '.join(candidates)})" if len(candidates) > 1 else ""
                raise RuntimeError(f"No matches{tried}")
            candidate, match = hit
            print(f"click_image: matched {candidate}")
            if folder:
                remember_click_image_match(folder, candidate)
            actions.mouse_move(math.ceil(match.x + match.width / 2), math.ceil(match.y + match.height / 2))
            time.sleep(1)
            actions.user.super_click()
        except Exception as e:
            app.notify(f"Failed to click the image: {image_name}. Error: {str(e)}")
        time.sleep(1)

    def start_image_click(image_name: str, interval: float):
        """Start repeatedly clicking an image at the given interval"""
        global image_click_job
        actions.user.game_stop()
        # Perform the first click straight away so the action happens on button press
        actions.user.click_image(image_name)
        interval_ms = f"{int(interval * 1000)}ms"
        image_click_job = cron.interval(interval_ms, lambda: actions.user.click_image(image_name))

    def stop_image_click():
        """Stop any repeating image clicks"""
        global image_click_job
        if image_click_job:
            cron.cancel(image_click_job)
            image_click_job = None
    def set_global_variable(var_name: str, value: Any):
        """Set a global variable"""
        globals()[var_name] = value
    def press_key_if_condition_met(key: str, condition: str, requirement: str):
        """Press a key if a condition is met"""
        if globals()[condition] == requirement:
            actions.key(key)
    def set_input_volume(volume: int):
        """
        Sets the input volume on macOS. For gaming with discord and talon.
        
        :param volume: An integer representing the desired input volume (0-100).
        """
        if not 0 <= volume <= 100:
            print("Volume must be between 0 and 100.")
            return
        
        try:
            subprocess.run(['osascript', '-e', f"set volume input volume {volume}"], check=True)
            print(f"Input volume set to {volume}%.")
        except subprocess.CalledProcessError as e:
            print(f"Failed to set input volume. Error: {e}")

    if __name__ == "__main__":
        if len(sys.argv) != 2:
            print("Usage: python3 set_input_volume.py <volume>")
            sys.exit(1)
        
        try:
            volume = int(sys.argv[1])
            set_input_volume(volume)
        except ValueError:
            print("Please provide a valid integer for the volume.")
            sys.exit(1)
    def switch_microphone(mic_name: str) -> None:
        """
        Switches the audio input source to the specified microphone using SwitchAudioSource.
        
        Args:
            mic_name (str): The name of the microphone to switch to.
        """
        try:
            # Get the list of available audio input sources
            result = subprocess.run(
                ['SwitchAudioSource', '-a', '-t', 'input'], 
                capture_output=True, text=True, check=True
            )
            
            # Check if the specified microphone is in the list
            available_mics = result.stdout.splitlines()
            if mic_name not in available_mics:
                print(f"Microphone '{mic_name}' not found. Available microphones are:")
                for mic in available_mics:
                    print(f"- {mic}")
                return
            
            # Switch to the specified microphone
            subprocess.run(
                ['SwitchAudioSource', '-s', mic_name, '-t', 'input'], 
                check=True
            )
            print(f"Switched to '{mic_name}' microphone.")
        
        except subprocess.CalledProcessError as e:
            print(f"Error switching microphone: {e}")
    def press_key_x_times(key: str, times: int, interval: float):
        """Press a key a specified number of times with a specified interval"""
        for i in range(times):
            actions.key(key)
            time.sleep(interval)
    def press_digits(digits: str, interval: float = 0.05):
        """Press each character of a digit string as an individual key (keypad entry)"""
        for ch in digits:
            actions.key(ch)
            time.sleep(interval)
    def hold_key(key: str, duration_ms: int):
        """Hold a key down for a specified duration in milliseconds"""
        actions.key(f"{key}:down")
        time.sleep(duration_ms / 1000)
        actions.key(f"{key}:up")
    def hold_key_x_times(key: str, times: int, duration_ms: int, interval: float):
        """Hold a key down for a specified duration, multiple times, with a specified interval"""
        for i in range(times):
            actions.key(f"{key}:down")
            time.sleep(duration_ms / 1000)
            actions.key(f"{key}:up")
            if i < times - 1:  # Don't sleep after the last press
                time.sleep(interval)
    def noise_step(key_to_hold: str, interval: float):
        """Hold a key for a specified interval"""
        actions.user.noise_start(key_to_hold)
        time.sleep(interval)
        actions.user.noise_stop(key_to_hold)
    def start_left_eye_closed_cron(eye_closed_key: str):
        """Starts a cron job to check if the eye is closed"""
        global cron_left_eye_closed
        cron_left_eye_closed = cron.after("500ms", lambda: actions.key(f"{eye_closed_key}:down"))
    def stop_left_eye_closed_cron(eye_closed_key: str):
        """Stops the cron job to check if the eye is closed"""
        global cron_left_eye_closed
        cron.cancel(cron_left_eye_closed)
        actions.key(f"{eye_closed_key}:up")
    def start_right_eye_closed_cron(eye_closed_key: str):
        """Starts a cron job to check if the eye is closed"""
        global cron_right_eye_closed
        cron_right_eye_closed = cron.after("500ms", lambda: actions.key(f"{eye_closed_key}:down"))
    def stop_right_eye_closed_cron(eye_closed_key: str):
        """Stops the cron job to check if the eye is closed"""
        global cron_right_eye_closed
        cron.cancel(cron_right_eye_closed)
        actions.key(f"{eye_closed_key}:up")
    def brow_kiss():
        """Kiss with the brow"""
        if brow_direction == "up":
            actions.key("left")
        elif brow_direction == "down":
            actions.key("right")
    def brow_raspberry():
        """Raspberry with the brow"""
        if brow_direction == "up":
            actions.key("up")
        elif brow_direction == "down":
            actions.key("down")
    def gamepad_east_up():
        """Actions taken when the east button on the gamepad is released"""
        if not settings.get("user.gamepad_east_enabled"):
            return
        actions.user.game_stop()

    def gamepad_east_down():
        """Actions taken when the east button on the gamepad is pressed"""
        if not settings.get("user.gamepad_east_enabled"):
            print("EAST DOWN: disabled by user.gamepad_east_enabled")
            return
        print("EAST DOWN: handler fired")
        config_path = "/Users/jarrod/.talon/user/jarrod/gaming/helpers/button_interval.json"
        button_to_press = actions.user.get_value_from_json_file(config_path, "button")
        interval_in_seconds = actions.user.get_value_from_json_file(config_path, "interval")
        action_type = actions.user.get_value_from_json_file(config_path, "action_type", default="key")

        key_hold = actions.user.get_value_from_json_file(config_path, "key_hold", default=0)

        if action_type == "single_press":
            actions.key(button_to_press)
            actions.user.hud_publish_content(f"Tapped {button_to_press}", "example", "Pressing button")
            return

        if action_type == "hold":
            global held_button
            held_button = button_to_press
            actions.key(f"{button_to_press}:down")
            actions.user.hud_publish_content(f"Holding {button_to_press}", "example", "Pressing button")
            return

        if action_type == "grinding":
            battle_image = actions.user.get_value_from_json_file(config_path, "battle_image")
            dir_hold = actions.user.get_value_from_json_file(config_path, "dir_hold", default=0)
            victory_image = actions.user.get_value_from_json_file(config_path, "victory_image", default="")
            uses_wasd = actions.user.get_value_from_json_file(config_path, "uses_wasd")
            actions.user.start_grinding(button_to_press, int(interval_in_seconds), battle_image, int(dir_hold), victory_image, int(key_hold), int(uses_wasd))
            actions.user.hud_publish_content(f"Grinding with {button_to_press}", "example", "Pressing button")
            return

        if action_type == "image":
            actions.user.start_image_click(button_to_press, interval_in_seconds)
            hud_message = f'Clicking {button_to_press} every {interval_in_seconds} seconds'
        else:
            actions.user.start_keypress(button_to_press, interval_in_seconds, int(key_hold))
            hud_message = f'Pressing {button_to_press} every {interval_in_seconds} seconds'

        actions.user.hud_publish_content(hud_message, 'example', 'Pressing button')
    def daily_exercise_reminder():
        """Reminds me to do daily exercises"""
        date_last_called = storage.get("user.date_last_called")
        today = str(date.today())
        if date_last_called != today:
            app.notify("Remember to FEMDAC if you haven't already today.")
            storage.set("user.date_last_called", today)
        else:
            print("No need for exercise reminder today.")
    def enable_ocr_click_button():
        """Enables OCR click or pathfinding based on game settings"""
        actions.user.game_stop()

        if not settings.get("user.keep_tracker_on_ocr"):
            actions.user.disconnect_ocr_eye_tracker()
        else:
            actions.user.connect_ocr_eye_tracker()
        
        # Check if current game uses pathfinding instead of mouse clicking
        if settings.get("user.uses_pathfinding"):
            # Add pathfinding tag to existing context instead of replacing
            current_tags = list(ctx.tags) if ctx.tags else []
            print(f"DEBUG: Before adding pathfinding tag - current tags: {current_tags}")
            print(f"DEBUG: Current disambiguation color setting: {settings.get('user.disambiguation_number_color', 'NOT_SET')}")
            if "user.ocr_pathfinding_button" not in current_tags:
                current_tags.append("user.ocr_pathfinding_button")
            ctx.tags = current_tags
            print(f"DEBUG: After adding pathfinding tag - new tags: {current_tags}")
            print("Enabled pathfinding mode for OCR navigation")
        else:
            # Add click tag to existing context instead of replacing  
            current_tags = list(ctx.tags) if ctx.tags else []
            if "user.ocr_click_button" not in current_tags:
                current_tags.append("user.ocr_click_button")
            ctx.tags = current_tags
            print("Enabled mouse click mode for OCR navigation")
    
    def disable_ocr_click_button():
        """Disables both OCR click and pathfinding modes"""

        # No need to reconnect if already connected
        if not settings.get("user.keep_tracker_on_ocr"):
            actions.user.connect_ocr_eye_tracker()

        # Remove only the OCR tags, keep other existing tags
        current_tags = list(ctx.tags) if ctx.tags else []
        current_tags = [tag for tag in current_tags if tag not in ["user.ocr_pathfinding_button", "user.ocr_click_button"]]
        ctx.tags = current_tags
        print("Disabled OCR navigation mode")

        advance_image = settings.get("user.ocr_release_advance_image")
        if advance_image:
            advance_button = settings.get("user.ocr_release_advance_button")
            advance_interval = settings.get("user.ocr_release_advance_interval")
            print(f"OCR release: auto-advancing with {advance_button} while {advance_image} is visible")
            actions.user.conditional_image_button_press(advance_button, advance_image, advance_interval, True, 0, True, advance_button)
    def ocr_click_text(text: Any):
        """Move to onscreen text (showing the disambiguation overlay if ambiguous), then OCR-click.
        The click runs inside the gaze-ocr generator, so it waits for 'choose <n>'."""
        require_choose = settings.get("user.ocr_disambiguation_require_choose")
        require_choose_ctx.tags = ["user.ocr_disambiguation_require_choose"] if require_choose else []
        actions.user.apply_game_ocr_aliases()
        actions.user.move_cursor_to_text_and_do(text, actions.user.ocr_click_with_delay)
    def ocr_click_with_delay():
        """Wait user.click_settle_delay ms for the game to register the hover, then super_click"""
        delay_ms = settings.get("user.click_settle_delay")
        if delay_ms > 0:
            time.sleep(delay_ms / 1000)
        print(f"OCR click: settle={delay_ms}ms hold={settings.get('user.super_click_duration')}s at {ctrl.mouse_pos()}")
        actions.user.super_click()
    def click_string(text: str, instance: int = 0):
        """OCR-click a literal on-screen string (for macros in .talon files).
        Takes a fresh screenshot, auto-picks the best match (no disambiguation overlay,
        so the macro continues synchronously), waits user.click_settle_delay ms for the
        hover to register, super-clicks, and raises if the text isn't found.
        instance=0 picks the match nearest the gaze/mouse; instance=N (1-based) picks the
        Nth match in reading order (top-to-bottom, then left-to-right).
        Waits 500ms before the OCR screenshot (lets menus opened by a preceding key press
        settle) and 500ms after clicking, so calls can be chained without explicit sleeps."""
        actions.sleep("500ms")
        actions.user.apply_game_ocr_aliases()
        if instance <= 0:
            actions.user.move_cursor_to_text_and_do(
                _UntimedText(text), actions.user.ocr_click_with_delay, disambiguate=False
            )
        else:
            from .pathfinding.ocr.text_detection import find_gaze_ocr_controller
            controller = find_gaze_ocr_controller()
            if controller is None:
                raise RuntimeError("click_string: talon-gaze-ocr controller not found")
            matches = controller.read_nearby().find_matching_words(text)
            centred = [
                ((m[0].left + m[-1].right) / 2, (m[0].top + m[-1].bottom) / 2, m[0].height,
                 " ".join(w.text for w in m))
                for m in matches
            ]
            # Reading order: group into rows (centre y within one text height of the
            # row's first match), so a label sitting slightly higher on the same visual
            # row as a button doesn't jump ahead of it.
            centred.sort(key=lambda c: c[1])
            rows = []
            for c in centred:
                if rows and abs(c[1] - rows[-1][0][1]) <= rows[-1][0][2]:
                    rows[-1].append(c)
                else:
                    rows.append([c])
            ordered = [c for row in rows for c in sorted(row, key=lambda c: c[0])]
            print(f"click_string('{text}', {instance}): "
                  + ", ".join(f"#{i + 1} '{c[3]}'@({c[0]:.0f},{c[1]:.0f})" for i, c in enumerate(ordered)))
            if instance > len(ordered):
                raise RuntimeError(
                    f"click_string: wanted instance {instance} of '{text}' but found {len(ordered)}"
                )
            x, y = ordered[instance - 1][:2]
            actions.mouse_move(x, y)
            actions.user.ocr_click_with_delay()
        actions.sleep("500ms")
    def restart_steam_game():
        """Restart the running Steam game (streamed via Moonlight): alt-esc to the Steam
        library, click STOP, confirm, then click PLAY (first instance, since 'PLAY TIME'
        also matches)."""
        actions.user.game_stop()
        actions.key("alt-esc")
        actions.sleep("2s")
        actions.user.click_string("STOP")
        actions.sleep("1s")
        actions.user.click_string("Confirm")
        actions.sleep("5s")
        actions.user.click_string("PLAY", 1)
    def game_click_spot(phrase: str, delay: str = "500ms", return_delay: str = "700ms"):
        """Clicks a saved screen-spot (held press) after waiting `delay` (talon duration,
        e.g. "1s") at the spot. Raises if the spot isn't saved, rather than clicking
        wherever the mouse happens to be. Waits `return_delay` after the click (streamed
        games lag, and moving away too soon swallows the click), then returns the cursor
        to where it started, like screen-spots' click_spot."""
        start_x = actions.mouse_x()
        start_y = actions.mouse_y()
        if not actions.user.move_to_spot(phrase):
            raise ValueError(f"game_click_spot: no saved spot '{phrase}'")
        actions.sleep(delay)
        actions.user.super_click()
        actions.sleep(return_delay)
        if settings.get("user.screen_spots_slow_move_enabled"):
            actions.user.slow_mouse_move(start_x, start_y)
        else:
            actions.mouse_move(start_x, start_y)
    def release_all_arrow_keys_except_one(arrow_key: str):
        """Releases all arrow keys except one"""
        arrow_keys = ["left", "right", "up", "down"]
        for key in arrow_keys:
            if key != arrow_key:
                actions.key(f"{key}:up")
    def repeat_button_with_cron(button: str, center_camera: str = "no"):
        """Repeats a button press with a cron job"""
        global button_presser_job, repeat_button_speed
        actions.user.game_stop()
        if center_camera == "yes":
            actions.key(f"{button}:down")
            time.sleep(1)
            actions.key(f"{button}:up") 
            actions.user.centre_camera()
            time.sleep(1)
        button_presser_job = cron.interval(f"{repeat_button_speed}ms", lambda: actions.key(button))

    def repeat_diagonal_with_cron(button1: str, button2: str, rmb: bool = False):
        """Repeats two button presses simultaneously with a cron job.
        If rmb=True, each tick drives RMB compass movement instead of keys."""
        global button_presser_job, repeat_button_speed
        actions.user.game_stop()
        button_presser_job = cron.interval(f"{repeat_button_speed}ms", lambda: actions.user.diagonal(button1, button2, 1, "False", False, rmb))
    def stop_and_press_key(key: str):
        """Stops all actions and presses a key"""
        actions.user.game_stop()
        cron.after("10ms", lambda: actions.key(key))
    def image_appeared_on_screen(image: str, region: Any = None):
        """Detects if an image appears on screen (optionally only within region)"""
        # returns true with a specific image of piece on the screen.
        return len(find_image_matches(image, region)) > 0
    def auto_progress_start():
        """Start the battle auto-progress checker (press auto_progress_button when all auto_progress_images are visible)"""
        global auto_progress_job
        if auto_progress_job:
            cron.cancel(auto_progress_job)
        auto_progress_state["last_check"] = 0.0
        auto_progress_state["last_press"] = 0.0
        reset_auto_progress_countdown()
        auto_progress_job = cron.interval(f"{AUTO_PROGRESS_TICK_MS}ms", auto_progress_tick)
        set_auto_progress_hud(current_auto_progress_hud_state())
    def auto_progress_debug():
        """Print where each auto_progress_image matches in the active window (as window fractions) and whether it is inside its region"""
        win = ui.active_window().rect
        image_list = split_auto_progress_images(settings.get("user.auto_progress_images"))
        regions = parse_auto_progress_regions(settings.get("user.auto_progress_regions"), len(image_list), win)
        tolerance = settings.get("user.image_color_tolerance")
        print(f"auto_progress_debug: window {win} image_color_tolerance={tolerance}")
        for image, region in zip(image_list, regions):
            matches = actions.user.mouse_helper_find_template_relative(f"{images_to_click_location}{image}", 0, 0, win)
            in_region = actions.user.image_appeared_on_screen(image, region)
            print(f"auto_progress_debug: {image} in_region={in_region} region={region}")
            for m in matches:
                fx = (m.x - win.x) / win.width
                fy = (m.y - win.y) / win.height
                fw = m.width / win.width
                fh = m.height / win.height
                diff = image_color_diff(f"{images_to_click_location}{image}", m)
                passes = "n/a" if tolerance < 0 else diff <= tolerance
                print(f"  match abs=({m.x:.0f},{m.y:.0f},{m.width:.0f},{m.height:.0f}) frac=({fx:.3f},{fy:.3f},{fw:.3f},{fh:.3f}) color_diff={diff:.1f} passes_color={passes}")
        if auto_progress_timing_enabled():
            words = auto_progress_text_words()
            delay_ms, desc = auto_progress_delay_ms(words)
            print(f"auto_progress_debug: {desc} = {delay_ms}ms: {' '.join(words)}")
            if settings.get("user.ms_per_syllable") > 0:
                breakdown = " ".join(f"{w}={n}{'' if src == 'cmu' else '~'}" for w in words for n, src in [word_syllables(w)])
                print(f"auto_progress_debug: syllables (~ = estimated): {breakdown}")
    def auto_progress_stop():
        """Stop the battle auto-progress checker"""
        global auto_progress_job
        if auto_progress_job:
            cron.cancel(auto_progress_job)
            auto_progress_job = None
        set_auto_progress_hud(None)
    def start_grinding(action_button: str, interval: int, battle_image: str, dir_hold: int = 0, victory_image: str = "", key_hold: int = -1, uses_wasd: int = -1):
        """Start grinding in a game

        Args:
            action_button: Button to press during battle and victory screens
            interval: Time in milliseconds between grinding attempts
            battle_image: Image to detect for battle state
            dir_hold: Time in milliseconds to hold direction keys (default: 0 for instant press)
            victory_image: Image to detect for victory screen (default: "" for no victory detection)
            key_hold: ms to hold each key press (-1 = use the key_hold setting)
            uses_wasd: 1/0 to force WASD/arrows (-1 = use the user.uses_wasd setting)
        """
        global grinding_job
        actions.user.game_stop()
        grinding_job = cron.interval(f"{interval}ms", lambda: actions.user.grinding(action_button, battle_image, dir_hold, victory_image, key_hold, uses_wasd))
    def grinding(action_button: str, battle_image: str, dir_hold: int = 0, victory_image: str = "", key_hold: int = -1, uses_wasd: int = -1):
        """If the battle or victory image is on the screen then press the action button, otherwise press a random direction button"""
        # Explicit values let grinding run outside the game's context (e.g. from gamepad east,
        # when user.game mode is off and the game's settings() block doesn't apply)
        use_wasd = settings.get("user.uses_wasd") if uses_wasd < 0 else bool(uses_wasd)
        hold_ms = settings.get("key_hold", 0) if key_hold < 0 else key_hold
        if use_wasd:
            directions = ["a", "d", "w", "s"]  # left, right, up, down in WASD
        else:
            directions = ["left", "right", "up", "down"]

        def press(key: str, ms: float):
            if ms > 0:
                actions.key(f"{key}:down")
                time.sleep(ms / 1000.0)
                actions.key(f"{key}:up")
            else:
                actions.key(key)

        # Check for battle or victory screen
        if actions.user.image_appeared_on_screen(battle_image):
            press(action_button, hold_ms)
        elif victory_image and actions.user.image_appeared_on_screen(victory_image):
            press(action_button, hold_ms)
        else:
            # Walk around looking for battles
            direction = directions[random.randint(0,3)]
            press(direction, dir_hold if dir_hold > 0 else hold_ms)
    def calculate_betterinput_duration(action_str: str) -> int:
        """Calculate total duration of a betterinput sequence in milliseconds

        Parses sleep symbols like |500ms, |2000ms, |1s, etc.
        Returns total sleep duration in milliseconds.
        """
        import re
        total_ms = 0
        # Match sleep symbols: |<number><unit> where unit is optional (ms/s)
        sleep_pattern = r'\|(\d+)(ms|s)?'
        matches = re.findall(sleep_pattern, action_str)

        for duration, unit in matches:
            duration_int = int(duration)
            if unit == 's':
                total_ms += duration_int * 1000
            else:  # 'ms' or empty (defaults to ms)
                total_ms += duration_int

        return total_ms

    def conditional_image_button_press(action_button: str, image_name: str, wait_time: int = 0, image_present: bool = True, wait_before: int = 0, stop_first: bool = True, initial_button: str = "", press_final_button: str = "", flash_tolerance_ms: int = 0):
        """Presses a button if an image is present or not present on the screen

        Args:
            action_button: The button to press while waiting for image condition
            image_name: Path to the image file to detect
            wait_time: Interval in milliseconds to check for the image
            image_present: If True, press action_button while image is present; if False, while absent
            wait_before: Delay in milliseconds before starting the image check (will be auto-adjusted
                        if initial_button contains a betterinput sequence with sleep symbols)
            stop_first: If True, call game_stop() before starting
            initial_button: Optional button/sequence to press before image check starts.
                           Accepts simple keys ("return") or betterinput sequences ("space | 500ms | return")
            press_final_button: Optional button to press after image condition is met
            flash_tolerance_ms: For blinking images. If > 0, the screen is sampled every
                           FLASH_SAMPLE_MS and the image counts as visible if it was seen within
                           the last flash_tolerance_ms. 0 = original single-sample behaviour.
        """
        global conditional_image_job
        global conditional_image_delay_job
        if stop_first:
            actions.user.game_stop()

        condition = "visible" if image_present else "not visible"
        flash_note = f" (flash tolerance {flash_tolerance_ms}ms)" if flash_tolerance_ms > 0 else ""
        actions.user.hud_publish_content(
            f"Pressing {action_button} every {wait_time}ms while {image_name} is {condition}{flash_note}",
            "example", "Pressing button")

        def start_conditional_check():
            global conditional_image_job
            if flash_tolerance_ms > 0:
                now = time.monotonic()
                flash_state.clear()
                flash_state.update({
                    "active": True,
                    "start": now,
                    "last_seen": None,
                    # Pretend a press just happened so the first press waits for a sighting
                    "last_press": now,
                    "seen_since_press": False,
                })
                conditional_image_job = cron.interval(f"{FLASH_SAMPLE_MS}ms", lambda: actions.user.conditional_image_flash_helper(action_button, image_name, wait_time, image_present, flash_tolerance_ms, press_final_button))
            elif image_present:
                conditional_image_job = cron.interval(f"{wait_time}ms", lambda: actions.user.conditional_image_button_press_helper(action_button, image_name, True, press_final_button))
            else:
                conditional_image_job = cron.interval(f"{wait_time}ms", lambda: actions.user.conditional_image_button_press_helper(action_button, image_name, False, press_final_button))

        # Calculate adjusted wait_before to ensure conditional check doesn't start
        # until initial_button sequence completes
        adjusted_wait_before = wait_before
        if initial_button:
            # Calculate duration of initial_button sequence
            initial_button_duration = actions.user.calculate_betterinput_duration(initial_button)
            if initial_button_duration > 0:
                # 50ms for cron.after delay + sequence duration + 50ms buffer
                minimum_wait = 50 + initial_button_duration + 50
                # Use the maximum of user-specified wait_before and calculated minimum
                adjusted_wait_before = max(wait_before, minimum_wait)

            # Press initial button asynchronously after game_stop settles
            # Supports both simple keys ("return") and betterinput sequences ("space | 500ms | return")
            cron.after("50ms", lambda: actions.user.betterinput_simple(initial_button))

        if adjusted_wait_before > 0:
            conditional_image_delay_job = cron.after(f"{adjusted_wait_before}ms", start_conditional_check)
        else:
            start_conditional_check()
    def conditional_image_button_press_helper(action_button: str, image_name: str, image_present: bool, press_final_button: str = ""):
        """Helper function for conditional image button press"""
        global conditional_image_job
        # Check if the image is present on the screen
        # If it is, press the action button, otherwise cancel the cron job
        image_found = actions.user.image_appeared_on_screen(image_name)
        if image_found == image_present:
            actions.key(action_button)
        else:
            # Schedule both cancel and final press outside this callback context
            def cleanup_and_final():
                global conditional_image_job
                cron.cancel(conditional_image_job)
                conditional_image_job = None
                actions.user.hud_disable_id('Text panel')
                if press_final_button:
                    time.sleep(0.5)  # Wait for game to be ready
                    actions.key(press_final_button)
            cron.after("10ms", cleanup_and_final)
    def conditional_image_flash_helper(action_button: str, image_name: str, wait_time: int, image_present: bool, flash_tolerance_ms: int, press_final_button: str = ""):
        """Flash-tolerant sampler for conditional_image_button_press (handles blinking images)"""
        global conditional_image_job
        if not flash_state.get("active"):
            return
        now = time.monotonic()
        tolerance = flash_tolerance_ms / 1000
        last_press = flash_state["last_press"]
        since_press = now - last_press
        if since_press >= FLASH_STALE_AFTER_PRESS_MS / 1000 and actions.user.image_appeared_on_screen(image_name):
            flash_state["last_seen"] = now
            flash_state["seen_since_press"] = True
        last_seen = flash_state["last_seen"]

        if image_present:
            # Absence is measured from the later of the last sighting and the last press,
            # so text-scroll gaps after a press are tolerated.
            reference = max(last_seen or 0, last_press)
            condition_met = (now - reference) < tolerance
            should_press = flash_state["seen_since_press"] and since_press >= wait_time / 1000
        else:
            # Any sighting (even one blink) means the image is present -> stop.
            # Only press once it has stayed unseen for a full tolerance window.
            condition_met = last_seen is None
            should_press = (now - flash_state["start"]) >= tolerance and since_press >= wait_time / 1000

        if condition_met:
            if should_press:
                actions.key(action_button)
                flash_state["last_press"] = now
                flash_state["seen_since_press"] = False
            return

        flash_state["active"] = False
        print(f"conditional_image_flash_helper: {image_name} condition ended, stopping")

        def cleanup_and_final():
            global conditional_image_job
            cron.cancel(conditional_image_job)
            conditional_image_job = None
            actions.user.hud_disable_id('Text panel')
            if press_final_button:
                time.sleep(0.5)  # Wait for game to be ready
                actions.key(press_final_button)
        cron.after("10ms", cleanup_and_final)
    def click_then_wait(wait_time: int):
        """Clicks the mouse then waits for a specified time"""
        actions.user.super_click()
        time.sleep(wait_time)
    def double_click_then_wait(wait_time: int):
        """Double clicks the mouse then waits for a specified time"""
        actions.user.super_click(0.01)
        actions.user.super_click(0.01)
        actions.user.super_click(0.01)
        time.sleep(wait_time)
    def eyebrow_toggle():
        """Toggles the eyebrow"""
        global brow_rotate
        if brow_rotate == "no":
            actions.user.set_global_variable("brow_rotate", "yes")
        else:
            actions.user.set_global_variable("brow_rotate", "no")
        actions.user.hud_publish_content(f'Toggled eyebrow rotation to {brow_rotate}', 'example', 'Eyebrow rotation')
    def divide_by_forty_five(number: int):
        """Divides a number by 45"""
        if number == 0:
            return 0
        else:
            return number / 45
    def multi_keypress(key_to_press: str, interval: int, times: float):
        """Presses a key multiple times"""
        for i in range(int(times)):
            actions.key(key_to_press)
            time.sleep(interval)
    def move_mouse_relative(direction: str, movement_distance: int = None):
        """moves the mouse relative to the current position"""
        if movement_distance is None:
            movement_distance = settings.get("user.mouse_movement_distance")
        if direction == "up":
            ctrl.mouse_move(ctrl.mouse_pos()[0], ctrl.mouse_pos()[1] - movement_distance)
        elif direction == "right":
            ctrl.mouse_move(ctrl.mouse_pos()[0] + movement_distance, ctrl.mouse_pos()[1])
        elif direction == "down":
            ctrl.mouse_move(ctrl.mouse_pos()[0], ctrl.mouse_pos()[1] + movement_distance)
        elif direction == "left":
            ctrl.mouse_move(ctrl.mouse_pos()[0] - movement_distance, ctrl.mouse_pos()[1])
    def relative_mouse_mover(direction: str):
        """Moves the mouse on a scheduled interval"""
        actions.user.game_stop()
        global mouse_mover_job 
        mouse_movement_speed = settings.get("user.mouse_movement_speed")
        mouse_movement_distance = settings.get("user.mouse_movement_distance")
        mouse_mover_job = cron.interval(f"{mouse_movement_speed}ms", lambda: actions.user.move_mouse_relative(direction))
    def centre_camera():
        """Centre the camera behind the player. Configured via user.centre_camera_method."""
        method = settings.get("user.centre_camera_method")
        if method == "double_rmb":
            ctrl.mouse_click(button=1)
            time.sleep(0.05)
            ctrl.mouse_click(button=1)
        elif method == "rmb":
            ctrl.mouse_click(button=1)
        elif method == "lmb":
            ctrl.mouse_click(button=0)
        else:
            actions.key(method)
    def diagonal_3d(dir1: str, dir2: str, stagger: str = "no"):
        """Travel diagonally in a 3d game.

        Non-blocking: schedules each step via cron.after so the calling handler
        returns immediately. This avoids blocking Talon's input thread while a
        controller key is still physically held, which would otherwise cause
        the held-controller-key and the synthetic key events to conflict at
        the OS level."""
        actions.user.game_stop()
        forward_button = settings.get("user.forward_button")
        def press_dirs():
            actions.key(f"{dir1}:down")
            actions.key(f"{dir2}:down")
        def release_dirs():
            actions.key(f"{dir1}:up")
            actions.key(f"{dir2}:up")
        def centre():
            actions.user.centre_camera()
        def finish():
            if looking_around == "no":
                if stagger == "yes":
                    actions.user.repeat_diagonal_with_cron(forward_button, forward_button)
                else:
                    actions.key(f"{forward_button}:down")
        cron.after("500ms", press_dirs)
        cron.after("1000ms", release_dirs)
        cron.after("2000ms", centre)
        cron.after("3000ms", finish)
    def betterinput_simple(action_str: str):
        """Simple wrapper for betterinput with no bindings or options"""
        actions.user.betterinput(action_str, "", {})

    def betterinput_with_sleep(action_str: str, sleep_time: str):
        """BetterInput with sleep_every_nth for games that can't queue inputs"""
        actions.user.betterinput(action_str, "", {
            "sleep_default": sleep_time,
            "sleep_every_nth": 1
        })

    def betterinput_cron(action_str: str):
        """Executes betterinput actions using cron, allowing other inputs during waits

        Example: "space |4000ms space" - presses space, waits 4 seconds asynchronously,
        then presses space again while allowing other inputs during the wait.
        """
        global betterinput_cron_jobs
        # Cancel any existing jobs
        actions.user.betterinput_cron_cancel()

        import re

        # Parse the action string
        components = action_str.split()
        cumulative_delay = 0

        for component in components:
            # Check if it's a sleep symbol
            sleep_match = re.match(r'\|(\d+)(ms|s)?', component)
            if sleep_match:
                duration, unit = sleep_match.groups()
                duration_int = int(duration)
                if unit == 's':
                    cumulative_delay += duration_int * 1000
                else:  # 'ms' or None (defaults to ms)
                    cumulative_delay += duration_int
            else:
                # It's an action, schedule it with the cumulative delay
                if cumulative_delay == 0:
                    # Execute immediately
                    actions.user.betterinput_simple(component)
                else:
                    # Schedule with delay - need to capture component in closure properly
                    def make_action(action):
                        return lambda: actions.user.betterinput_simple(action)

                    job = cron.after(f"{cumulative_delay}ms", make_action(component))
                    betterinput_cron_jobs.append(job)

    def betterinput_cron_cancel():
        """Cancels all pending betterinput_cron jobs"""
        global betterinput_cron_jobs
        for job in betterinput_cron_jobs:
            try:
                cron.cancel(job)
            except:
                pass
        betterinput_cron_jobs = []

    def game_scroll(direction: str, ticks: int, interval: str = "30ms"):
        """Scroll one wheel notch at a time with a pause between notches.
        Streamed games (Moonlight) coalesce rapid bursts of wheel events into
        roughly one notch, so each notch needs its own gap to register.
        Runs on a cron interval so Talon isn't blocked; a new call (or game_stop)
        cancels any scroll still in progress.
        direction: "up" or "down" (wheel direction, as in mouse_scroll_up/down)."""
        global game_scroll_job
        if direction == "up":
            scroll = actions.user.mouse_scroll_up
        elif direction == "down":
            scroll = actions.user.mouse_scroll_down
        else:
            raise ValueError(f"game_scroll: invalid direction {direction!r}")
        actions.user.game_scroll_stop()
        remaining = int(ticks)
        if remaining <= 0:
            return

        def tick():
            nonlocal remaining
            scroll()
            remaining -= 1
            if remaining <= 0:
                actions.user.game_scroll_stop()

        # First notch immediately, the rest spaced by interval
        tick()
        if remaining > 0:
            game_scroll_job = cron.interval(interval, tick)

    def game_scroll_stop():
        """Cancel a game_scroll still in progress"""
        global game_scroll_job
        if game_scroll_job:
            cron.cancel(game_scroll_job)
            game_scroll_job = None

    def simple_math(expression: str) -> float:
        """Evaluates a simple math expression and returns the result"""
        try:
            # Only allow safe characters
            if not re.match(r'^[0-9+\-*/().\s]+$', expression):
                raise ValueError("Invalid characters in expression")
            result = eval(expression)
            return result
        except Exception as e:
            print(f"Error evaluating expression: {e}")
            return 0
