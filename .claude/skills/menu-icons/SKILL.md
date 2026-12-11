---
name: menu-icons
description: Turn a game's on-screen menu icons into click_image templates and voice commands. Use when Jarrod has an icon-based (non-text) menu open in a game and wants each icon saved to gaming/images_to_click and bound to a voice command in the game's .talon file.
---

# Menu icons → click_image templates + voice commands

Icons can't be reached by OCR pathfinding, so each one becomes a template for
`user.click_image()` (gaming/helpers/gaming.py), which finds it with
talon_ui_helper's `mouse_helper_find_template_relative` (talon `locate`, threshold 0.9).

All paths below are relative to `~/.talon/user/jarrod/`. `SKILL` = `.claude/skills/menu-icons`.

## 1. Screenshot the game
```bash
claude_helpers/game_test.sh gaming/games/<game>.talon 'print("snap")' --screenshot
ls -t claude_helpers/screenshots | head -1
```
Exit 2/3 = the game isn't running or a different streaming game is active. Stop and tell Jarrod.
Then Read the newest screenshot.

## 2. Identify icons
- List every clickable icon. Skip text buttons and tabs, because OCR pathfinding already handles them.
- Name each one by what it does (tooltip, convention, glyph). Put uncertain names in the final summary so Jarrod can rename them.
- Read shows a downscaled image and reports a factor ("Multiply coordinates by 1.27"). Convert each icon's bounding box to **full-resolution** pixels with that factor.
- Crop to the inner glyph plus a small margin. Leave out button frames and backgrounds that change on hover or selection.

## 3. Crop (must be half scale)
```bash
$SKILL/scripts/crop_icon.sh <screenshot> <x> <y> <w> <h> gaming/images_to_click/<game>_<name>.png
```
Screenshots are physical Retina pixels, but `locate` matches at **half** that scale.
Full-scale crops match nothing (learned the hard way on Shadowrun). The script crops,
then halves. Read each output to check it shows the right icon.

## 4. Verify every template matches exactly once, before binding
```bash
claude_helpers/game_test.sh gaming/games/<game>.talon 'p="/Users/jarrod/.talon/user/jarrod/gaming/images_to_click/<game>_"; [print(n, len(actions.user.mouse_helper_find_template_relative(p+n+".png"))) for n in ["a","b"]]' --wait 0
```
- 0 matches: wrong scale, or the crop includes a part that changes. Re-crop tighter.
- More than 1 match: the icon isn't unique on screen. Crop a bigger, more distinctive area.
- Test while the mouse is at (0,0) (`click_image` moves it there first), so the cursor doesn't hide an icon.

## 5. Append voice commands to `gaming/games/<game>.talon`
```
# Menu icons (templates in gaming/images_to_click/<game>_*.png)
^<spoken name>$: user.click_image("<game>_<name>.png")
```
- Read the file first. Don't reuse existing phrases. For risky single words (help, power, save), add a word, e.g. "help button" or "save menu".
- Then `tail -10 ~/.talon/talon.log`. Expect `DEBUG init: [~] .../<game>.talon` with no errors.

## 6. Test in game
Test one harmless icon with mimic and a screenshot, and confirm the expected screen opened:
```bash
claude_helpers/game_test.sh gaming/games/<game>.talon 'mimic("<spoken name>")' --mimic --wait 3 --screenshot
```
Don't click destructive icons (quit, power, delete, load) in testing. Return the
game to the state Jarrod left it in. Report a table of spoken phrase → file → what it
does, and which icons were actually clicked versus only verified by match.
