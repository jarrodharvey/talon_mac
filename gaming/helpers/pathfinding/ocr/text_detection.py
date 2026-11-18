"""
OCR text detection and coordinate finding for pathfinding system.

Handles text coordinate detection, fuzzy matching, and homophone support.
"""

from talon import Module, actions, settings

# Import RapidFuzz for fuzzy text matching (same as talon-gaze-ocr).
# It is vendored in talon-gaze-ocr/.subtrees, which gaze-ocr only puts on sys.path
# while it imports. jarrod/ loads before talon-gaze-ocr at Talon startup, so add the
# same path temporarily here; otherwise fuzzy + multi-word phrase matching is silently
# disabled until this file happens to hot-reload.
import sys
from pathlib import Path

_RAPIDFUZZ_SUBTREE = str(Path(__file__).resolve().parents[5] / "talon-gaze-ocr/.subtrees/rapidfuzz/src")
_saved_path = sys.path.copy()
try:
    if _RAPIDFUZZ_SUBTREE not in sys.path:
        sys.path.append(_RAPIDFUZZ_SUBTREE)
    from rapidfuzz import fuzz
    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    print("RapidFuzz not available - fuzzy matching disabled")
    RAPIDFUZZ_AVAILABLE = False
finally:
    sys.path = _saved_path

# Import Jaro-Winkler for phonetic similarity (same as talon-gaze-ocr)
try:
    import jarowinkler
    JAROWINKLER_AVAILABLE = True
except ImportError:
    print("Jaro-Winkler not available - phonetic matching disabled")
    JAROWINKLER_AVAILABLE = False

mod = Module()

# Essential fallback homophones (only when community system unavailable)
BASIC_HOMOPHONES = {
    "to": ["too", "two"],
    "too": ["to", "two"], 
    "two": ["to", "too"],
    "there": ["their", "they're"],
    "their": ["there", "they're"],
    "they're": ["there", "their"],
    "your": ["you're"],
    "you're": ["your"],
    "its": ["it's"],
    "it's": ["its"]
}

# Global variable for text width tracking
current_target_width = 0

# OCR sometimes reads pixel-font Latin letters as Cyrillic look-alikes
# (Pokemon Red: ATTACK -> "ДТТ4СК", POKE -> "роке"), which fuzzy matching can't score.
_CYRILLIC_LOOKALIKES = str.maketrans({
    "А": "A", "В": "B", "Д": "A", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
    "Р": "P", "С": "C", "Т": "T", "У": "Y", "Х": "X",
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o",
    "р": "p", "с": "c", "т": "t", "у": "y", "х": "x",
})


class _OcrWord:
    __slots__ = ("text", "left", "top", "width", "height")

    def __init__(self, word):
        self.text = word.text.translate(_CYRILLIC_LOOKALIKES)
        self.left = word.left
        self.top = word.top
        self.width = word.width
        self.height = word.height


class _OcrRow:
    __slots__ = ("words", "center", "height")

    def __init__(self, word, center):
        self.words = [word]
        self.center = center
        self.height = word.height


def ocr_rows(ocr_lines):
    """Regroup OCR words into visual rows and normalise look-alike characters.

    OCR can split one on-screen row into several lines (Pokemon Red: "DOUBLE" and
    "KICK" come back as separate lines), which stops phrase matching from pairing
    them. Words whose vertical centres are within half a word height of a row's
    first word join that row; each row is ordered left to right.
    """
    words = [_OcrWord(w) for line in ocr_lines for w in line.words]
    words.sort(key=lambda w: w.top + w.height / 2)
    rows = []
    for word in words:
        center = word.top + word.height / 2
        row = rows[-1] if rows else None
        if row and abs(center - row.center) <= min(word.height, row.height) / 2:
            row.words.append(word)
        else:
            rows.append(_OcrRow(word, center))
    for row in rows:
        row.words.sort(key=lambda w: w.left)
    return rows

def find_phrase_sequences(target_text: str, ocr_lines, fuzzy_threshold: float = 0.8, max_gap: int = None):
    """Find multi-word phrase sequences in OCR lines using sliding window approach (talon-gaze-ocr method)"""
    target_words = target_text.lower().split()
    if len(target_words) <= 1:
        return []  # Single words should use existing word-based matching

    if max_gap is None:
        max_gap = settings.get("user.phrase_adjacency_gap", 80)

    phrase_matches = []

    for line_idx, line in enumerate(ocr_lines):
        if len(line.words) < len(target_words):
            continue  # Line too short to contain the phrase

        # Sliding window approach: try all possible positions
        for start_idx in range(len(line.words) - len(target_words) + 1):
            candidate_words = line.words[start_idx:start_idx + len(target_words)]

            # Check if words are adjacent (only whitespace between them)
            adjacent = True
            for i in range(len(candidate_words) - 1):
                current_word = candidate_words[i]
                next_word = candidate_words[i + 1]

                # Words are adjacent if next word starts close to where current word ends
                gap = next_word.left - (current_word.left + current_word.width)
                if gap > max_gap:
                    adjacent = False
                    break
            
            if not adjacent:
                continue
            
            # Create candidate phrase text
            candidate_phrase = ' '.join([w.text for w in candidate_words])
            
            # Score the complete phrase using fuzzy matching
            if RAPIDFUZZ_AVAILABLE:
                score = fuzz.ratio(target_text.lower(), candidate_phrase.lower()) / 100.0
                if score >= fuzzy_threshold:
                    # Calculate phrase bounding box (first word top-left to last word bottom-right)
                    first_word = candidate_words[0]
                    last_word = candidate_words[-1]
                    
                    phrase_info = {
                        'coords': (
                            first_word.left,  # Left edge of first word (matches single word behavior)
                            first_word.top + first_word.height // 2  # Vertical center of first word
                        ),
                        'text': candidate_phrase,
                        'width': (last_word.left + last_word.width) - first_word.left,
                        'height': max(first_word.height, last_word.height),
                        'line': line_idx,
                        'word_start': start_idx,
                        'word_count': len(candidate_words),
                        'fuzzy_score': score,
                        'is_phrase': True
                    }
                    phrase_matches.append(phrase_info)
                    print(f"  ✓ Phrase match: '{candidate_phrase}' (score: {score:.2f}) at {phrase_info['coords']}")
    
    return phrase_matches

def get_homophones_for_word(word: str) -> list:
    """Get homophones using community system with fallback to basic set"""
    try:
        # Try community homophones system first
        homophones = actions.user.homophones_get(word.lower())
        if homophones and len(homophones) > 1:
            return homophones
    except:
        pass
    
    # Fallback to basic homophones
    return BASIC_HOMOPHONES.get(word.lower(), [word])

def normalize_text_for_fuzzy_matching(text: str) -> str:
    """Normalize text for fuzzy matching (same as talon-gaze-ocr)"""
    return text.lower().replace("\u2019", "'")

def score_word_fuzzy(candidate_text: str, target_text: str, threshold: float) -> float:
    """Score a word using multi-algorithm fuzzy matching with enhanced homophone support"""
    candidate_normalized = normalize_text_for_fuzzy_matching(candidate_text)
    target_normalized = normalize_text_for_fuzzy_matching(target_text)
    
    # Get homophones using community system with fallback
    homophones = get_homophones_for_word(target_normalized)
    
    # Ensure target is included (normalize homophones to lowercase)
    homophones_normalized = [normalize_text_for_fuzzy_matching(h) for h in homophones]
    if target_normalized not in homophones_normalized:
        homophones_normalized.append(target_normalized)
    
    # Single-character OCR fragments (stray letters, cursor glyphs) score 1.0 on
    # partial ratio against almost any target, so only accept them as exact matches
    if len(candidate_normalized.strip()) <= 1:
        return 1.0 if candidate_normalized in homophones_normalized else 0.0
    
    best_score = 0.0
    best_method = None
    best_homophone = None
    
    # Try each homophone with multiple algorithms
    for homophone in homophones_normalized:
        # 1. Exact match (highest priority)
        if candidate_normalized == homophone:
            print(f"    EXACT match: '{candidate_normalized}' == '{homophone}' = 1.00")
            return 1.0
        
        # 2. Jaro-Winkler similarity (excellent for phonetic matching like fire/file)
        if JAROWINKLER_AVAILABLE:
            try:
                jw_score = jarowinkler.jarowinkler_similarity(candidate_normalized, homophone)
                if jw_score > best_score and jw_score >= 0.75:  # Stricter threshold for phonetic to avoid false positives
                    best_score = jw_score
                    best_method = f"Jaro-Winkler vs '{homophone}'"
                    best_homophone = homophone
            except Exception as e:
                print(f"Jaro-Winkler error for '{homophone}' vs '{candidate_normalized}': {e}")
        
        # 3. RapidFuzz algorithms (if available)
        if RAPIDFUZZ_AVAILABLE:
            try:
                # Standard ratio
                ratio_score = fuzz.ratio(homophone, candidate_normalized) / 100.0
                if ratio_score > best_score and ratio_score >= threshold:
                    best_score = ratio_score
                    best_method = f"Ratio vs '{homophone}'"
                    best_homophone = homophone
                
                # Partial ratio (good for substring matching)
                partial_score = fuzz.partial_ratio(homophone, candidate_normalized) / 100.0
                if partial_score > best_score and partial_score >= threshold:
                    best_score = partial_score
                    best_method = f"Partial ratio vs '{homophone}'"
                    best_homophone = homophone
                
                # Token sort ratio (good for word order independence)
                token_score = fuzz.token_sort_ratio(homophone, candidate_normalized) / 100.0
                if token_score > best_score and token_score >= threshold:
                    best_score = token_score
                    best_method = f"Token sort vs '{homophone}'"
                    best_homophone = homophone
                    
            except Exception as e:
                print(f"RapidFuzz error for '{homophone}' vs '{candidate_normalized}': {e}")
    
    # Debug logging
    if best_score > 0 and best_method:
        print(f"    Best fuzzy match: {best_method} = {best_score:.3f}")
    elif len(homophones_normalized) > 1:
        print(f"    No fuzzy matches above threshold {threshold:.2f} for '{candidate_normalized}' vs homophones {homophones_normalized}")
    
    return best_score

TITLEBAR_BUTTON_SUBROLES = ("AXCloseButton", "AXMinimizeButton", "AXZoomButton", "AXFullScreenButton")

def game_content_rect():
    """Active window rect minus its title bar (measured from the traffic-light buttons).
    Windows without title-bar buttons (borderless/full-screen) have no title bar, so the full rect is returned."""
    from talon import ui
    from talon.types import Rect
    win = ui.active_window()
    rect = win.rect
    buttons = []
    for child in win.element.children:
        try:
            if child.get("AXSubrole") in TITLEBAR_BUTTON_SUBROLES:
                buttons.append((child.get("AXPosition"), child.get("AXSize")))
        except Exception:
            continue
    if not buttons:
        print(f"OCR REGION: '{win.title}' has no title bar, using window rect {rect}")
        return rect
    titlebar_bottom = max(
        pos.y + size.height + (pos.y - rect.y) for pos, size in buttons
    )
    content = Rect(rect.x, titlebar_bottom, rect.width, rect.y + rect.height - titlebar_bottom)
    print(f"OCR REGION: '{win.title}' window {rect} -> content {content}")
    return content

def read_game_window(gaze_ocr_controller):
    """OCR only the active window's content area (no title bar, nothing outside the window).
    Stores the result as the controller's latest contents so latest_screen_contents() consumers see it."""
    r = game_content_rect()
    bbox = (int(r.x), int(r.y), int(r.x + r.width), int(r.y + r.height))
    contents = gaze_ocr_controller.ocr_reader.read_screen(bbox)
    gaze_ocr_controller._latest_screen_contents = contents
    return contents

def filter_outside_active_window(text_matches):
    """Drop OCR results outside the game window's content area (excludes the title bar and e.g. the menu-bar clock)"""
    rect = game_content_rect()
    filtered = []
    for match in text_matches:
        x, y = match.get('coords', (0, 0))
        if rect.x <= x <= rect.x + rect.width and rect.y <= y <= rect.y + rect.height:
            filtered.append(match)
        else:
            print(f"DEBUG: Excluded '{match.get('text', '')}' at {(x, y)} (outside active window)")
    return filtered

def filter_ocr_results(text_matches):
    """Apply all OCR result filters (currently: drop results outside the active window).
    The talon_hud overlay is kept out of captures via user.talon_hud_allows_capture = false."""
    return filter_outside_active_window(text_matches)

@mod.action_class
class OCRTextDetectionActions:
    def get_text_coordinates(target_text: str, source_command: str = None):
        """Find coordinates of text using OCR with fuzzy matching support"""
        try:
            # Disconnect eye tracker to scan full screen
            actions.user.disconnect_ocr_eye_tracker()


            # Trigger OCR scan without visual overlay
            
            # Try different approaches to access the OCR controller
            import sys
            gaze_ocr_controller = None
            
            # Method 1: Check sys.modules for loaded gaze_ocr_talon
            for module_name, module in sys.modules.items():
                if 'gaze_ocr' in module_name and hasattr(module, 'gaze_ocr_controller'):
                    gaze_ocr_controller = module.gaze_ocr_controller
                    print(f"Found gaze_ocr_controller via sys.modules in: {module_name}")
                    break
            
            # Method 2: Try accessing through globals 
            if not gaze_ocr_controller:
                import builtins
                if hasattr(builtins, 'gaze_ocr_controller'):
                    gaze_ocr_controller = builtins.gaze_ocr_controller
                    print("Found gaze_ocr_controller in builtins")
            
            # Method 3: Try direct import approach
            if not gaze_ocr_controller:
                try:
                    import importlib.util
                    spec = importlib.util.spec_from_file_location(
                        "gaze_ocr_talon", 
                        "/Users/jarrod/.talon/user/talon-gaze-ocr/gaze_ocr_talon.py"
                    )
                    if spec and spec.loader:
                        module = importlib.util.module_from_spec(spec)
                        # Don't execute - just see if we can access existing instance
                        print("Could load module spec, but need existing instance")
                except Exception as e:
                    print(f"Import approach failed: {e}")
            
            if gaze_ocr_controller:
                # Trigger OCR scan without overlay
                read_game_window(gaze_ocr_controller)
                
                # Get the latest screen contents
                contents = gaze_ocr_controller.latest_screen_contents()
                print(f"Got OCR contents with {len(contents.result.lines)} lines")
                
                # Search for the target text
                # PHASE 1: Try phrase sequence matching first (multi-word phrases)
                text_matches = []
                all_words = []  # Store all words for potential fuzzy matching
                
                # Check if this is a multi-word phrase
                target_words = target_text.split()
                if len(target_words) > 1:
                    print(f"Multi-word target detected: '{target_text}' -> {target_words}")
                    fuzzy_threshold = settings.get("user.menu_fuzzy_threshold", 0.8)
                    phrase_matches = find_phrase_sequences(target_text, ocr_rows(contents.result.lines), fuzzy_threshold)
                    if phrase_matches:
                        # Filter early so Phase 2 can run if all Phase 1 matches were outside the window
                        phrase_matches = filter_ocr_results(phrase_matches)
                    if phrase_matches:
                        phrase_matches.sort(key=lambda x: x['fuzzy_score'], reverse=True)
                        text_matches = phrase_matches
                        print(f"Found {len(text_matches)} phrase sequence matches for '{target_text}' (best score: {text_matches[0]['fuzzy_score']:.2f})")

                # PHASE 2: If no phrase matches, try individual word matching (original behavior)
                if not text_matches:
                    print(f"No phrase matches found, trying individual word matching for '{target_text}'")

                    for line_idx, line in enumerate(ocr_rows(contents.result.lines)):
                        for word_idx, word in enumerate(line.words):
                            print(f"Line {line_idx}, Word {word_idx}: '{word.text}' at ({word.left}, {word.top})")

                            # Store word for potential fuzzy matching
                            word_info = {
                                'coords': (word.left, word.top + word.height//2),
                                'text': word.text,
                                'width': word.width,
                                'line': line_idx,
                                'word': word_idx
                            }
                            all_words.append(word_info)

                            # Try exact matching first (current behavior)
                            if target_text.lower() in word.text.lower():
                                text_matches.append(word_info)

                    # Drop out-of-window matches first so they can't block fuzzy matching
                    if text_matches:
                        text_matches = filter_ocr_results(text_matches)

                    # If exact matches found, use them
                    if text_matches:
                        print(f"Found {len(text_matches)} exact word matches for '{target_text}'")
                    elif settings.get("user.menu_enable_fuzzy_matching") and RAPIDFUZZ_AVAILABLE and all_words:
                        if len(target_words) > 1:
                            # Multi-word target: retry phrase matching with relaxed gap (2x)
                            print(f"Retrying phrase match with relaxed adjacency gap for '{target_text}'...")
                            relaxed_gap = settings.get("user.phrase_adjacency_gap", 80) * 2
                            phrase_matches = find_phrase_sequences(
                                target_text, ocr_rows(contents.result.lines), fuzzy_threshold * 0.9,
                                max_gap=relaxed_gap
                            )
                            if phrase_matches:
                                phrase_matches.sort(key=lambda x: x['fuzzy_score'], reverse=True)
                                text_matches = phrase_matches
                                print(f"Found {len(text_matches)} relaxed phrase matches for '{target_text}'")
                            else:
                                print(f"No matches found for multi-word target '{target_text}' even with relaxed gap")
                        else:
                            # Single word: existing fuzzy matching behavior
                            print(f"No exact matches for '{target_text}', trying fuzzy matching...")
                            fuzzy_threshold = settings.get("user.menu_fuzzy_threshold")
                            fuzzy_matches = []

                            for word_info in all_words:
                                score = score_word_fuzzy(word_info['text'], target_text, fuzzy_threshold)
                                print(f"  Testing '{word_info['text']}' vs '{target_text}': score {score:.2f} (threshold: {fuzzy_threshold:.2f})")
                                if score >= fuzzy_threshold:
                                    word_info['fuzzy_score'] = score
                                    fuzzy_matches.append(word_info)
                                    print(f"  ✓ Fuzzy match: '{word_info['text']}' (score: {score:.2f})")

                            if fuzzy_matches:
                                # Sort by score (best first) and use fuzzy matches
                                fuzzy_matches.sort(key=lambda x: x['fuzzy_score'], reverse=True)
                                text_matches = fuzzy_matches
                                print(f"Found {len(text_matches)} fuzzy word matches for '{target_text}' (best score: {text_matches[0]['fuzzy_score']:.2f})")
                            else:
                                print(f"No fuzzy matches found for '{target_text}' above threshold {fuzzy_threshold:.2f}")

                # Filter out results outside the active window
                if text_matches:
                    text_matches = filter_ocr_results(text_matches)

                if text_matches:
                    global current_target_width

                    if len(text_matches) == 1:
                        # Single match - use it
                        match = text_matches[0]
                        print(f"Found single '{target_text}' at center coordinates: {match['coords']}")
                        current_target_width = match['width']
                        actions.user.connect_ocr_eye_tracker()
                        return match['coords']
                    else:
                        # Sort by position for consistent ordering (top-to-bottom, left-to-right)
                        text_matches.sort(key=lambda m: (m['coords'][1], m['coords'][0]))
                        
                        # Multiple matches - pick closest to current cursor
                        print(f"Found {len(text_matches)} instances of '{target_text}' (sorted by position):")
                        for i, match in enumerate(text_matches):
                            print(f"  {i+1}. '{match['text']}' at {match['coords']} (Line {match['line']}, Word {match['word']})")
                        
                        # Get current cursor position to choose closest text
                        cursor_pos = actions.user.find_cursor_flexible()
                        if cursor_pos:
                            best_match = None
                            min_distance = float('inf')
                            
                            for match in text_matches:
                                distance = actions.user.calculate_distance(cursor_pos, match['coords'])
                                print(f"  Distance from cursor {cursor_pos} to '{match['text']}' at {match['coords']}: {distance:.1f}px")
                                if distance < min_distance:
                                    min_distance = distance
                                    best_match = match
                            
                            if best_match:
                                print(f"Selected closest '{target_text}' at {best_match['coords']} (distance: {min_distance:.1f}px)")
                                current_target_width = best_match['width']
                                actions.user.connect_ocr_eye_tracker()
                                return best_match['coords']
                        else:
                            # No cursor found, use first match
                            match = text_matches[0]
                            print(f"No cursor found, using first '{target_text}' at {match['coords']}")
                            current_target_width = match['width']
                            actions.user.connect_ocr_eye_tracker()
                            return match['coords']
                
                print(f"Text '{target_text}' not found in OCR results")
            else:
                print("Could not find gaze_ocr_controller via any method")


            # Reconnect eye tracker
            actions.user.connect_ocr_eye_tracker()
            return None

        except Exception as e:
            print(f"Error getting text coordinates: {str(e)}")
            actions.user.connect_ocr_eye_tracker()
            return None

    def check_if_disambiguation_needed(target_text: str, source_command: str = None) -> bool:
        """Check if multiple matches exist for the target text without doing full disambiguation"""
        try:
            # Disconnect eye tracker to scan full screen
            actions.user.disconnect_ocr_eye_tracker()


            # Try different approaches to access the OCR controller
            import sys
            gaze_ocr_controller = None
            
            # Method 1: Check sys.modules for loaded gaze_ocr_talon
            for module_name, module in sys.modules.items():
                if 'gaze_ocr' in module_name and hasattr(module, 'gaze_ocr_controller'):
                    gaze_ocr_controller = module.gaze_ocr_controller
                    break
            
            if gaze_ocr_controller:
                # Trigger OCR scan without overlay
                read_game_window(gaze_ocr_controller)
                
                # Get the latest screen contents
                contents = gaze_ocr_controller.latest_screen_contents()

                # Multi-word targets: count phrase matches. Scoring each word against the
                # whole phrase counts "DOUBLE" and "KICK" as two separate matches.
                if len(target_text.split()) > 1:
                    phrase_matches = find_phrase_sequences(
                        target_text, ocr_rows(contents.result.lines),
                        settings.get("user.menu_fuzzy_threshold", 0.8))
                    phrase_matches = filter_ocr_results(phrase_matches) if phrase_matches else []
                    if phrase_matches:
                        actions.user.connect_ocr_eye_tracker()
                        result = len(phrase_matches) > 1
                        print(f"Disambiguation check for '{target_text}': {len(phrase_matches)} phrase matches found, needs_disambiguation={result}")
                        return result

                # Count matches
                text_matches = []
                all_words = []
                
                for line_idx, line in enumerate(ocr_rows(contents.result.lines)):
                    for word_idx, word in enumerate(line.words):
                        # Store word for potential fuzzy matching
                        word_info = {
                            'coords': (word.left, word.top + word.height // 2),
                            'text': word.text,
                            'width': word.width,
                            'height': word.height,
                            'line': line_idx,
                            'word': word_idx
                        }
                        all_words.append(word_info)
                        
                        # Try exact matching first
                        if target_text.lower() in word.text.lower():
                            text_matches.append(word_info)
                
                # Drop out-of-window matches first so they can't block fuzzy matching
                if text_matches:
                    text_matches = filter_ocr_results(text_matches)

                # Check fuzzy matching if no exact matches
                if not text_matches and settings.get("user.menu_enable_fuzzy_matching") and RAPIDFUZZ_AVAILABLE and all_words:
                    fuzzy_threshold = settings.get("user.menu_fuzzy_threshold")

                    for word_info in all_words:
                        score = score_word_fuzzy(word_info['text'], target_text, fuzzy_threshold)
                        if score >= fuzzy_threshold:
                            text_matches.append(word_info)

                # Filter out results outside the active window
                if text_matches:
                    text_matches = filter_ocr_results(text_matches)


                # Reconnect eye tracker
                actions.user.connect_ocr_eye_tracker()

                # Return True if more than one match
                result = len(text_matches) > 1
                print(f"Disambiguation check for '{target_text}': {len(text_matches)} matches found, needs_disambiguation={result}")
                return result
            else:
                print("Could not find gaze_ocr_controller for disambiguation check")
                # Reconnect eye tracker
                actions.user.connect_ocr_eye_tracker()
                return False

        except Exception as e:
            print(f"Error checking disambiguation need: {str(e)}")
            actions.user.connect_ocr_eye_tracker()
            return False

    def get_text_coordinates_generator(target_text: str, disambiguate: bool = True, source_command: str = None):
        """Generator version that yields multiple matches for disambiguation"""
        print(f"GENERATOR DEBUG: get_text_coordinates_generator called with target='{target_text}', disambiguate={disambiguate}")
        try:
            # Disconnect eye tracker to scan full screen
            actions.user.disconnect_ocr_eye_tracker()


            # Try different approaches to access the OCR controller
            import sys
            gaze_ocr_controller = None
            
            # Method 1: Check sys.modules for loaded gaze_ocr_talon
            for module_name, module in sys.modules.items():
                if 'gaze_ocr' in module_name and hasattr(module, 'gaze_ocr_controller'):
                    gaze_ocr_controller = module.gaze_ocr_controller
                    break
            
            if gaze_ocr_controller:
                # Trigger OCR scan without overlay
                read_game_window(gaze_ocr_controller)
                
                # Get the latest screen contents
                contents = gaze_ocr_controller.latest_screen_contents()
                
                # Search for the target text
                # PHASE 1: Try phrase sequence matching first (multi-word phrases)
                text_matches = []
                all_words = []
                
                # Check if this is a multi-word phrase
                target_words = target_text.split()
                if len(target_words) > 1:
                    print(f"Multi-word target detected: '{target_text}' -> {target_words}")
                    fuzzy_threshold = settings.get("user.menu_fuzzy_threshold", 0.8)
                    phrase_matches = find_phrase_sequences(target_text, ocr_rows(contents.result.lines), fuzzy_threshold)
                    if phrase_matches:
                        # Filter early so Phase 2 can run if all Phase 1 matches were outside the window
                        phrase_matches = filter_ocr_results(phrase_matches)
                    if phrase_matches:
                        phrase_matches.sort(key=lambda x: x['fuzzy_score'], reverse=True)
                        text_matches = phrase_matches
                        print(f"Found {len(text_matches)} phrase sequence matches for '{target_text}' (best score: {text_matches[0]['fuzzy_score']:.2f})")

                # PHASE 2: If no phrase matches, try individual word matching (original behavior)
                if not text_matches:
                    print(f"No phrase matches found, trying individual word matching for '{target_text}'")

                    for line_idx, line in enumerate(ocr_rows(contents.result.lines)):
                        for word_idx, word in enumerate(line.words):
                            # Store word for potential fuzzy matching
                            word_info = {
                                'coords': (word.left, word.top + word.height // 2),
                                'text': word.text,
                                'width': word.width,
                                'height': word.height,
                                'line': line_idx,
                                'word': word_idx
                            }
                            all_words.append(word_info)

                            # Try exact matching first
                            if target_text.lower() in word.text.lower():
                                text_matches.append(word_info)

                    # Drop out-of-window matches first so they can't block fuzzy matching
                    if text_matches:
                        text_matches = filter_ocr_results(text_matches)

                    # If exact matches found, use them
                    if text_matches:
                        print(f"Found {len(text_matches)} exact word matches for '{target_text}'")
                    elif settings.get("user.menu_enable_fuzzy_matching") and RAPIDFUZZ_AVAILABLE and all_words:
                        if len(target_words) > 1:
                            # Multi-word target: retry phrase matching with relaxed gap (2x)
                            print(f"Retrying phrase match with relaxed adjacency gap for '{target_text}'...")
                            relaxed_gap = settings.get("user.phrase_adjacency_gap", 80) * 2
                            phrase_matches = find_phrase_sequences(
                                target_text, ocr_rows(contents.result.lines), fuzzy_threshold * 0.9,
                                max_gap=relaxed_gap
                            )
                            if phrase_matches:
                                phrase_matches.sort(key=lambda x: x['fuzzy_score'], reverse=True)
                                text_matches = phrase_matches
                                print(f"Found {len(text_matches)} relaxed phrase matches for '{target_text}'")
                            else:
                                print(f"No matches found for multi-word target '{target_text}' even with relaxed gap")
                        else:
                            # Single word: existing fuzzy matching behavior
                            print(f"No exact matches for '{target_text}', trying fuzzy matching...")
                            fuzzy_threshold = settings.get("user.menu_fuzzy_threshold")
                            fuzzy_matches = []

                            for word_info in all_words:
                                score = score_word_fuzzy(word_info['text'], target_text, fuzzy_threshold)
                                if score >= fuzzy_threshold:
                                    word_info['fuzzy_score'] = score
                                    fuzzy_matches.append(word_info)

                            if fuzzy_matches:
                                # Sort by score (best first) and use fuzzy matches
                                fuzzy_matches.sort(key=lambda x: x['fuzzy_score'], reverse=True)
                                text_matches = fuzzy_matches
                                best_score = text_matches[0]['fuzzy_score'] if text_matches else 0
                                print(f"Found {len(text_matches)} fuzzy word matches for '{target_text}' (best score: {best_score:.2f})")

                # Filter out results outside the active window
                if text_matches:
                    text_matches = filter_ocr_results(text_matches)

                if text_matches:
                    if len(text_matches) == 1:
                        # Single match - return coordinates directly
                        match = text_matches[0]
                        print(f"Found single '{target_text}' at center coordinates: {match['coords']}")
                        actions.user.connect_ocr_eye_tracker()
                        return match['coords']
                    elif disambiguate:
                        # Sort by position for disambiguation (top-to-bottom, left-to-right)
                        text_matches.sort(key=lambda m: (m['coords'][1], m['coords'][0]))
                        
                        # Multiple matches - yield for disambiguation
                        print(f"Found {len(text_matches)} instances of '{target_text}', requiring disambiguation (sorted by position)")
                        for i, match in enumerate(text_matches):
                            print(f"  {i+1}. '{match['text']}' at {match['coords']}")
                        
                        # Yield matches and wait for user selection
                        chosen_match = yield text_matches
                        print(f"User chose match: '{chosen_match['text']}' at {chosen_match['coords']}")
                        print(f"SIMPLE_DEBUG: Coordinate fix starting now!")
                        
                        # CRITICAL FIX: The chosen_match contains NUMBER coordinates, not target word coordinates
                        # Find the actual target word closest to the selected number position
                        selected_number_coords = chosen_match['coords']
                        print(f"COORDINATE FIX: Selected number at {selected_number_coords}, finding closest '{target_text}' word")
                        
                        # Find closest target word to the selected number
                        closest_word = None
                        min_distance = float('inf')
                        
                        for match in text_matches:
                            # Calculate distance from number position to this word instance
                            word_coords = match['coords']
                            distance = actions.user.calculate_distance(selected_number_coords, word_coords)
                            print(f"  Distance from selected number {selected_number_coords} to '{match['text']}' at {word_coords}: {distance:.1f}px")
                            
                            if distance < min_distance:
                                min_distance = distance
                                closest_word = match
                        
                        if closest_word:
                            actual_target_coords = closest_word['coords']
                            print(f"COORDINATE FIX: Using closest word '{closest_word['text']}' at {actual_target_coords} (distance: {min_distance:.1f}px)")

                            # Trace the coordinate fix
                            from ..debug.coordinate_tracer import coord_tracer
                            coord_tracer.log_event('fixed', actual_target_coords, 'coordinate_fix', {
                                'original_number_coords': selected_number_coords,
                                'fixed_word_coords': actual_target_coords,
                                'word_text': closest_word['text'],
                                'distance': min_distance
                            })


                            actions.user.connect_ocr_eye_tracker()
                            return actual_target_coords
                        else:
                            # Fallback to chosen match if something goes wrong
                            print("COORDINATE FIX: Warning - couldn't find closest word, using selected match")
                            actions.user.connect_ocr_eye_tracker()
                            return chosen_match['coords']
                    else:
                        # Multiple matches but no disambiguation - use closest to cursor
                        cursor_pos = actions.user.find_cursor_flexible()
                        if cursor_pos:
                            best_match = None
                            min_distance = float('inf')
                            
                            for match in text_matches:
                                distance = actions.user.calculate_distance(cursor_pos, match['coords'])
                                if distance < min_distance:
                                    min_distance = distance
                                    best_match = match
                            
                            if best_match:
                                print(f"Selected closest '{target_text}' at {best_match['coords']} (distance: {min_distance:.1f}px)")
                                actions.user.connect_ocr_eye_tracker()
                                return best_match['coords']
                        else:
                            # No cursor found, use first match
                            match = text_matches[0]
                            print(f"No cursor found, using first '{target_text}' at {match['coords']}")
                            actions.user.connect_ocr_eye_tracker()
                            return match['coords']
                
                print(f"Text '{target_text}' not found in OCR results")
            else:
                print("Could not find gaze_ocr_controller via any method")


            # Reconnect eye tracker
            actions.user.connect_ocr_eye_tracker()
            return None

        except Exception as e:
            print(f"Error getting text coordinates: {str(e)}")
            actions.user.connect_ocr_eye_tracker()
            return None

    def check_if_disambiguation_needed(target_text: str, source_command: str = None) -> bool:
        """Check if multiple matches exist for the target text without doing full disambiguation"""
        try:
            # Disconnect eye tracker to scan full screen
            actions.user.disconnect_ocr_eye_tracker()


            # Try different approaches to access the OCR controller
            import sys
            gaze_ocr_controller = None
            
            # Method 1: Check sys.modules for loaded gaze_ocr_talon
            for module_name, module in sys.modules.items():
                if 'gaze_ocr' in module_name and hasattr(module, 'gaze_ocr_controller'):
                    gaze_ocr_controller = module.gaze_ocr_controller
                    break
            
            if gaze_ocr_controller:
                # Trigger OCR scan without overlay
                read_game_window(gaze_ocr_controller)
                
                # Get the latest screen contents
                contents = gaze_ocr_controller.latest_screen_contents()

                # Multi-word targets: count phrase matches. Scoring each word against the
                # whole phrase counts "DOUBLE" and "KICK" as two separate matches.
                if len(target_text.split()) > 1:
                    phrase_matches = find_phrase_sequences(
                        target_text, ocr_rows(contents.result.lines),
                        settings.get("user.menu_fuzzy_threshold", 0.8))
                    phrase_matches = filter_ocr_results(phrase_matches) if phrase_matches else []
                    if phrase_matches:
                        actions.user.connect_ocr_eye_tracker()
                        result = len(phrase_matches) > 1
                        print(f"Disambiguation check for '{target_text}': {len(phrase_matches)} phrase matches found, needs_disambiguation={result}")
                        return result

                # Count matches
                text_matches = []
                all_words = []
                
                for line_idx, line in enumerate(ocr_rows(contents.result.lines)):
                    for word_idx, word in enumerate(line.words):
                        # Store word for potential fuzzy matching
                        word_info = {
                            'coords': (word.left, word.top + word.height // 2),
                            'text': word.text,
                            'width': word.width,
                            'height': word.height,
                            'line': line_idx,
                            'word': word_idx
                        }
                        all_words.append(word_info)
                        
                        # Try exact matching first
                        if target_text.lower() in word.text.lower():
                            text_matches.append(word_info)
                
                # Drop out-of-window matches first so they can't block fuzzy matching
                if text_matches:
                    text_matches = filter_ocr_results(text_matches)

                # Check fuzzy matching if no exact matches
                if not text_matches and settings.get("user.menu_enable_fuzzy_matching") and RAPIDFUZZ_AVAILABLE and all_words:
                    fuzzy_threshold = settings.get("user.menu_fuzzy_threshold")

                    for word_info in all_words:
                        score = score_word_fuzzy(word_info['text'], target_text, fuzzy_threshold)
                        if score >= fuzzy_threshold:
                            text_matches.append(word_info)

                # Filter out results outside the active window
                if text_matches:
                    text_matches = filter_ocr_results(text_matches)


                # Reconnect eye tracker
                actions.user.connect_ocr_eye_tracker()

                # Return True if more than one match
                result = len(text_matches) > 1
                print(f"Disambiguation check for '{target_text}': {len(text_matches)} matches found, needs_disambiguation={result}")
                return result
            else:
                print("Could not find gaze_ocr_controller for disambiguation check")
                # Reconnect eye tracker
                actions.user.connect_ocr_eye_tracker()
                return False

        except Exception as e:
            print(f"Error checking disambiguation need: {str(e)}")
            actions.user.connect_ocr_eye_tracker()
            return False