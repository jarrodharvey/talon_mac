mode: user.game
app: moonlight
user.active_manual_game: shadowrun
-

settings():
    user.auto_progress_images = "shadowrun_chat.png"
    user.auto_progress_button = "return"
    user.ms_per_word = 350

tag(): user.cardinal_directions

parrot(click):
    user.game_stop()
    key("return")

parrot(tch):
    user.game_stop()
    key("esc")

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
    user.mouse_scroll_up()
    repeat(100)

^zoom in$: 
    user.mouse_scroll_down()
    repeat(100)
^zoom out$: 
    user.mouse_scroll_up()
    repeat(5)

# Menu icons (templates in gaming/images_to_click/shadowrun_*.png)
^help$: 
    key("esc")
    user.click_image("shadowrun_help.png")
^objectives$: 
    user.click_image("shadowrun_objectives.png")
^character$: 
    key("esc")
    user.click_image("shadowrun_character.png")
^inventory$: 
    key("esc")
    user.click_image("shadowrun_gear.png")
^save menu$: 
    key("esc")
    user.click_image("shadowrun_save.png")
