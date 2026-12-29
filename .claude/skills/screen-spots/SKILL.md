---
name: screen-spots
description: Save fixed on-screen positions in a game as screen-spots and bind them to voice commands with user.game_click_spot. Use when Jarrod wants to click a UI position whose contents change (per-character ability/weapon-function slots, item slots, hotbars), i.e. when menu-icons' image templates are the wrong tool because the icon varies but the location doesn't.
---

# Screen locations → screen-spots + voice commands

Location-based twin of the `menu-icons` skill. Instead of an image template, each
target is a saved mouse position in screen-spots (`../screen-spots/screen-spots.py`),
clicked with `user.game_click_spot(key)` (gaming/helpers/gaming.py). That action moves
to the spot, pauses 0.5s, then does a held `super_click`. It **raises** if the key isn't
saved, so out-of-range numbers do nothing instead of clicking wherever the mouse is.

Spots are stored globally in Talon storage, not per game. Always name keys
`<game> <group> <n>`, for example `shadowrun slot 1` or `shadowrun item 3`.

Paths are relative to `~/.talon/user/jarrod/`.

## 1. Screenshot the game
```bash
claude_helpers/game_test.sh gaming/games/<game>.talon 'print(ui.main_screen().rect)' --screenshot
```
Exit 2/3 means the game isn't live, so stop and tell Jarrod. Read the newest file in `claude_helpers/screenshots/`.

## 2. Identify spots
- Find the **centre** of each target in the displayed image. Number each group left→right (or top→bottom) from 1. Include empty slots too, because other characters fill them.
- Logical (Talon) coordinate = displayed × (Read's factor, e.g. 1.27) ÷ (screenshot width / `ui.main_screen().rect` width; 3024/1512 = 2 on the MacBook). Just use `f = full_width / displayed_width / 2`.

## 3. Save (with a settle delay!)
`save_spot` reads the *current* mouse position, and right after `mouse_move` that position
is still the **previous** one. Without a sleep, every spot gets its neighbour's
coordinates (this happened on the first Shadowrun run). Write a script to the scratchpad and exec it,
because the REPL is single-statement:
```python
f = 3024 / 2380 / 2
groups = {"slot": [595, 712, 829], "item": [1498, 1614]}   # displayed x; same y here
y = 1400
for g, xs in groups.items():
    for i, x in enumerate(xs, 1):
        actions.mouse_move(round(x * f), round(y * f)); actions.sleep("300ms")
        actions.user.save_spot(f"<game> {g} {i}")
# verify: move_to_spot each key, sleep 300ms, compare mouse_x/y to the expected value
```
```bash
echo "exec(open('<scratchpad>/save_spots.py').read())" | ~/.talon/bin/repl
```
Print expected vs actual for every key. All must match. (`storage.get("screen-spots")` doesn't work from the REPL, so verify through `move_to_spot`.)

## 4. Visual check
`actions.user.toggle_spot_heatmap()`, screenshot via game_test.sh, then toggle it off. The
dots show *every* saved spot, including other games', so look for one dot centred on each target.

## 5. Bind in `gaming/games/<game>.talon`
One numbered rule per group:
```
^slot <number_small>$: user.game_click_spot("<game> slot {number_small}")
```
grep `~/.talon/user` for phrase collisions first, then `tail ~/.talon/talon.log` for the `[~]` reload.

## 6. Test in game
Mute the mic first (`actions.sound.set_microphone("None")`, then restore the recorded mic).
```bash
claude_helpers/game_test.sh gaming/games/<game>.talon 'mimic("slot two")' --mimic --wait 3 --screenshot
```
Confirm the right thing got selected (e.g. Shadowrun's info bar names the weapon
function). Pick harmless targets and restore the original selection. Report a table of
phrase → spot key → logical (x,y) → what it hit.
