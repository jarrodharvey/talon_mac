"""
Treat the active game's disambiguation list as OCR aliases too.

gaming/game_disambiguation/*.talon-list maps a misheard/misread form to the
real word (`sweller: swellow`, `smellon: swellow`). Talon's vocabulary uses it
speech -> text; this module uses the same entries on the OCR side, so a target
of "swellow" also accepts on-screen "Smellon".

OCR matching is per word, so entries are paired word by word and only when the
key and value have the same word count ("quicker tuck: quick attack" gives
quicker~quick and tuck~attack; "will dose: bulldoze" is speech-only).
"""

import sys

from talon import Module, actions, registry

mod = Module()

DISAMBIGUATION_CONTEXT_MARKER = ".gaming.game_disambiguation."
VOCABULARY_LIST = "user.vocabulary"

# gaze-ocr reader homophone entries as they were before we touched them,
# so switching games doesn't leave the previous game's aliases behind.
_gaze_ocr_originals: dict = {}
_gaze_ocr_reader_id = None


def _normalize(word: str) -> str:
    # Same normalisation as screen-ocr's ScreenContents._normalize
    return word.lower().replace("’", "'")


def _active_alias_groups() -> dict[str, set[str]]:
    """word -> set of words OCR should treat as equivalent (including itself)."""
    groups: dict[str, set[str]] = {}
    active = set(map(id, registry.active_contexts()))
    for ctx_name, ctx in registry.contexts.items():
        if DISAMBIGUATION_CONTEXT_MARKER not in ctx_name or id(ctx) not in active:
            continue
        entries = ctx.lists.get(VOCABULARY_LIST, {})
        for spoken, written in entries.items():
            spoken_words = spoken.split()
            written_words = written.split()
            if len(spoken_words) != len(written_words):
                continue
            for misread, real in zip(spoken_words, written_words):
                misread, real = _normalize(misread), _normalize(real)
                if misread == real:
                    continue
                merged = groups.get(real, {real}) | groups.get(misread, {misread})
                for word in merged:
                    groups[word] = merged
    return groups


def _gaze_ocr_reader():
    for name, module in sys.modules.items():
        if name.endswith("gaze_ocr_talon") and hasattr(module, "ocr_reader"):
            return module.ocr_reader
    raise RuntimeError("ocr_misreads: talon-gaze-ocr's gaze_ocr_talon.ocr_reader not found")


@mod.action_class
class Actions:
    def game_ocr_aliases(word: str) -> list[str]:
        """Words the active game's disambiguation list treats as OCR-equivalent to word (excluding word)"""
        normalized = _normalize(word)
        aliases = _active_alias_groups().get(normalized, {normalized})
        return sorted(aliases - {normalized})

    def apply_game_ocr_aliases():
        """Load the active game's disambiguation entries into talon-gaze-ocr's homophone table"""
        global _gaze_ocr_reader_id
        reader = _gaze_ocr_reader()
        homophones = reader.homophones

        # gaze-ocr rebuilt its reader (homophones.csv changed); old originals are stale
        if _gaze_ocr_reader_id != id(reader):
            _gaze_ocr_originals.clear()
            _gaze_ocr_reader_id = id(reader)

        for word, original in _gaze_ocr_originals.items():
            if original is None:
                homophones.pop(word, None)
            else:
                homophones[word] = original
        _gaze_ocr_originals.clear()

        groups = _active_alias_groups()
        for word, group in groups.items():
            original = homophones.get(word)
            _gaze_ocr_originals[word] = original
            merged = set(group)
            if original is not None:
                merged.update(original)
            homophones[word] = sorted(merged)
        if groups:
            print(f"ocr_misreads: applied {len(groups)} OCR alias words to gaze-ocr")
