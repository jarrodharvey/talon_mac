mode: user.game
app: moonlight
user.active_manual_game: shadowrun
-

settings():
    user.auto_progress_images = "shadowrun_chat.png"
    user.auto_progress_button = "return"
    user.ms_per_syllable = 260
    # Only count words in the right-hand dialogue panel (below the speaker name),
    # not objective tooltips like "Look for a DVD player at the junkyard"
    user.auto_progress_text_region = "0.68,0.14,0.32,0.79"
    # Greyed-out ellipsis (dialogue choices showing) scores ~19; yellow should be well below
    user.image_color_tolerance = 10
    # Glyph-only marker crops: orange-vs-white quest/transition glyphs score ~8-21 right, ~52 wrong
    user.click_image_color_tolerance = 30
    user.travel_distance = 2
    # Cursor doesn't obscure the click_image templates here
    user.click_image_move_to_corner = false

tag(): user.pan_camera

parrot(click):
    user.game_stop()
    key("return")

parrot(tch):
    user.game_stop()
    key("esc")

^bang [<number_small>]$: 
    user.super_click()
    count = number_small or 1
    count = count - 1
    repeat(count)

# Moonlight coalesces burst wheel events, so scroll one spaced notch at a time.
# ~63px per notch on the karma screen; 9 notches = one page (last visible row becomes the top row).
^scroll [<number_small>]$:
    ticks = number_small or 1
    ticks = ticks * 9
    user.game_scroll("up", ticks)

^scroll up [<number_small>]$:
    ticks = number_small or 1
    ticks = ticks * 9
    user.game_scroll("down", ticks)

^camera$: 
    key("`")
    user.game_scroll("up", 100)

^zoom$:
    user.game_scroll("down", 15)
^zoom out$:
    user.game_scroll("up", 15)

# Menu icons (templates in gaming/images_to_click/shadowrun_*.png)


^character$: key("c")
^inventory$: key("g")

^car$: user.click_image("shadowrun_next_character.png")
^knock [<number_small>]$:
    count = number_small or 1
    count = count - 1
    user.click_image("shadowrun_next_character.png")
    user.super_click()
    repeat(count)
# Party portraits by position (top right), left to right
^car <number_small>$: user.game_click_spot("shadowrun car {number_small}")
^previous [<number_small>]$: 
    count = number_small or 1
    count = count - 1
    user.click_image("shadowrun_previous_character.png")
    user.super_click()
    repeat(count)

^save game$: key("f5")

^centre$: user.click_image("shadowrun_centre_camera.png")

^door$: user.click_image("shadowrun_door.png")
# Diamond area-exit marker (leave building)
^quest$: user.click_image("shadowrun_quest/")
^(transition)$: user.click_image("shadowrun_transition/")

^spellbook$: key("q")
^backpack$: key("e")
^cycle$: key("tab")


# EnemyHighlight BepInEx plugin on Beagler (source: ~/Developer/dragonfall-mods)
^enemy glow$: key("f6")
^glow brighter$: key("home")
^glow darker$: key("end")

# DialogueFont BepInEx plugin on Beagler (source: ~/Developer/dragonfall-mods)
^big text$: key("insert")
^text bigger$: key("pageup")
^text smaller$: key("pagedown")
^next font$: key("f4")

# HoverText BepInEx plugin: F12 cycles the enemy hover box size (1, 1.5, 2, 2.5, 3x)
^hover size$: key("f12")
# Shift+F12 cycles the narration/speech bubble size (1, 1.25, 1.5, 1.75, 2x)
^bubble size$: key("shift-f12")

^resolution$: key("f8")

^turn$: key("shift-return") 

^web <number_small>$: key("{number_small}")

# Weapon functions / item slots by position 
^slot <number_small>$: user.game_click_spot("shadowrun slot {number_small}", "2000ms")
^(item|spell) <number_small>$: user.game_click_spot("shadowrun item {number_small}", "2000ms")

# Keypad entry: "num five eight seven zero" -> 5870
^num <digit_string>$: user.press_digits(digit_string)

face(brow_outer_up_left:start): key("alt:down")
face(brow_outer_up_left:stop): key("alt:up")

# Slashed-square area-transition marker (e.g. "Exterior")
^(transition|exterior)$: user.click_image("shadowrun_transition.png")

^menu$: key("escape")