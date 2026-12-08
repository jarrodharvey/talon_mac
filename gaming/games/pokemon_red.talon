title: /pokemon_red/i
mode: user.game
app: SameBoy
-

settings():
    key_hold = 70
    # Gen 1 menus are mostly vertical lists; the battle menu is 2x2 (see below)
    user.navigation_mode = "vertical"
    # FIGHT and PKMN share a row, so arrival must check X too
    user.vertical_mode_check_x = 1
    user.cursor_directory = "pokemon_red"
    user.game_action_button = "x" 
    user.highlight_proximity_x = 90
    # Cursor sits ~12px below its row's text in both the move list and the bag.
    # Adjacent row: move list ~32px, bag ~62px+. 22 sits between 12 and 32.
    # (A one-off bag arrival of ~30px was OCR merging a name with its "x N" line.)
    user.highlight_proximity_y = 22
    user.uses_pathfinding = true
    user.navigation_interval = 100
    user.uses_wasd = false
    # Pixel font OCR misreads letters (SAVE -> "S4VE", Jaro-Winkler 0.85)
    user.menu_fuzzy_threshold = 0.8
    # Grid navigation. Width from battle menu (FIGHT->PKMN = 285).
    # Height from move list (48); battle menu rows are 95 apart, so it sends
    # 2 presses there and relies on the menu clamping at its edge.
    user.grid_unit_width = 285
    user.grid_unit_height = 48
    user.grid_key_hold_time = 200
    user.grid_key_interval = 50
    # Auto-dismiss battle messages: press x when in battle AND the dismiss arrow shows
    # (arrow first: it's absent most of the time, so most checks stop after one match)
    user.auto_progress_images = "pokemon_red_chat.png,pokemon_red_battles.png"
    user.auto_progress_button = "x"
    # Chat arrow only counts in the bottom text box's corner (~0.75, 0.89 of the window).
    # Shop item-list scroll arrow sits at ~0.65 and must not trigger.
    user.auto_progress_regions = "0.70,0.82,0.13,0.13;"

tag(): user.8bitdo_selite
tag(): user.user_arrows
tag(): user.cardinal_directions

# SameBoy button mappings:
# A: x
# B: z
# Start: enter
# Select: backspace
# D-pad: arrow keys

parrot(click): 
    user.game_stop()
    key("x")
parrot(tch): key("z")

^dialogue$: user.set_repeat_button("z", 2)
^speed$: user.set_repeat_button("x", 0.5)

key(`): 
    user.set_repeat_button("z", 2)
    user.conditional_image_button_press("x", "pokemon_red_chat.png", 2000, true, 0, true, "x", "x", 1500)

# The higher the number the slower the speed
^walk$: user.set_global_variable("repeat_button_speed", 700)
^jog$: user.set_global_variable("repeat_button_speed", 300)
^sprint$: user.set_global_variable("repeat_button_speed", 100)
^tiptoe$: user.set_global_variable("repeat_button_speed", 800)

bang: key("x")
dub|double: 
    user.game_stop()
    user.betterinput_with_sleep("x:2", "1000ms")
trip: 
    user.game_stop()
    user.betterinput_with_sleep("x:3", "1000ms")
quad: 
    user.game_stop()
    user.betterinput_with_sleep("x:4", "1000ms")

^back$: key("z")
^dack$: user.betterinput_with_sleep("z:2", "1500ms")
^track$: user.betterinput_with_sleep("z:3", "1500ms")
^quack$: user.betterinput_with_sleep("z:4", "1500ms")

^dang$: 
    user.game_stop()
    user.betterinput_with_sleep("down | x", "500ms")

^rang$: 
    user.game_stop()
    user.betterinput_with_sleep("right | x", "500ms")

^rubble$: 
    user.game_stop()
    user.betterinput_with_sleep("right | x | x", "500ms")

^lang$: 
    user.game_stop()
    user.betterinput_with_sleep("left | x", "500ms")

^menu$:
    user.game_stop()
    key("enter")

# Scroll a list until the item appears, then pathfind to it (no R1 needed)
seek <user.prose>: user.scroll_to_word(prose, "down")
seek up <user.prose>: user.scroll_to_word(prose, "up")

^go <user.prose>$: 
    key("x")
    user.navigate_to_word("switch", false, 0, "x", false, 1)

# Visual debug markers for pathfinding
^path debug [<user.prose>]$:
    target = prose or "Fight"
    user.show_pathfinding_debug_markers(target)

^path dismiss$:
    user.hide_pathfinding_debug_markers()

^calibrate grid$: user.calibrate_grid_units()

^actions <number>$: user.set_pathfinding_global_variable("default_action_button_count", number)

^switch$: key("backspace")

^(detail | description | catch)$: key("a")

^capture$: user.set_repeat_button("a", 1)

^next$: 
    key("x")
    user.conditional_image_button_press("z", "file_red_yes_no.png", 1000, false)

^door$: 
    user.game_stop()
    key("x")
    key("up:down")

^pokemon$: 
    user.game_stop()
    key("s")

# Battle menu is a non-wrapping 2x2, so up+left always lands on FIGHT. OCR is
# unreliable on that row: the ▶ cursor merges into the text ("AFIGHT", "FIGHT\F*]")
# and the whole row is sometimes dropped, so navigation can fail before it starts.
^fight$:
    user.game_stop()
    user.betterinput_with_sleep("up | left | x", "200ms")

^save game$:
    user.game_stop()
    key("enter")
    sleep(500ms)
    # Navigation runs async: x on SAVE, then x again 3s later (after the prompt text prints) on YES
    user.navigate_to_word("Save", false, 0, "x", false, 2, 3.0)

^inventory$:
    user.game_stop()
    key("enter")
    sleep(500ms)
    # Navigation runs async: x on SAVE, then x again 3s later (after the prompt text prints) on YES
    user.navigate_to_word("Item", false, 0, "x", false, 1)

^party$:
    user.game_stop()
    key("enter")
    sleep(500ms)
    # Navigation runs async: x on SAVE, then x again 3s later (after the prompt text prints) on YES
    user.navigate_to_word("Pokemon", false, 0, "x", false, 1)

^healing$: 
    user.game_stop()
    user.betterinput_with_sleep("x:5", "1000ms")
    sleep(7s)
    user.betterinput_with_sleep("z:4", "1500ms")

^grinding$: 
    user.game_stop()
    user.set_grinding_button("x", 100, "pokemon_red_battles.png")

^run away$:
    user.game_stop()
    user.betterinput_with_sleep("z | x | z", "500ms") 

^fishing$: 
    user.game_stop()
    key("x:down")
    key("backspace")
    key("x:up")