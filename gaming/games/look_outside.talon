user.active_manual_game: look outside
mode: user.game
app: moonlight
-

settings():
    key_hold = 90
    user.super_click_duration = 0.75
    user.click_settle_delay = 300
    user.auto_progress_images = "look_outside_chat.png"
    user.auto_progress_button = "return"
    user.ms_per_word = 150

tag(): user.cardinal_directions
tag(): user.user_arrows
tag(): user.8bitdo_selite

parrot(click): 
    user.game_stop()
    key("return")
parrot(tch):
    user.game_stop()
    key("escape")

^dialogue$: user.set_repeat_button("space", 4)
^battle$: user.set_repeat_button("space", 1)

key(`): user.stop_and_press_key("return")

^dang$: 
    user.game_stop()
    user.betterinput_with_sleep("down | return", "500ms")

^rang$: 
    user.game_stop()
    user.betterinput_with_sleep("right | return", "500ms")

^dub$: user.betterinput_with_sleep("return:2", "500ms")
^trip$: user.betterinput_with_sleep("return:3", "500ms")

^menu$: 
    user.game_stop()
    key("esc")

^save game$: 
    # Pick a random save slot so that you always have multiple saves
    save_number = user.random_int(0,19)
    user.game_stop()
    key("esc")
    sleep(2s)
    user.click_string("Save")
    key("down")
    repeat(save_number)
    key("return")
    sleep(2s)
    key("escape")

^walk$: user.set_global_variable("repeat_button_speed", 750)
^jog$: user.set_global_variable("repeat_button_speed", 500)
^sprint$: user.set_global_variable("repeat_button_speed", 250)
^tiptoe$: user.set_global_variable("repeat_button_speed", 1000)

^door$: user.betterinput_with_sleep("return:2", "2s")

^restart game$: 
    user.restart_steam_game()
    sleep(8s)
    user.click_string("Options")
    user.click_string("Fullscreen")
    sleep(2s)
    user.game_click_spot("outside back")
    sleep(2s)
    user.click_string("Continue")
    
^grab$: 
    user.game_stop()
    user.betterinput_with_sleep("return:3", "1000ms")

^equipment$: 
    user.game_stop()
    key("escape")
    user.click_string("Equip")
    sleep(1s)

^dash$: 
    user.game_stop()
    key("escape")
    user.click_string("Options")
    user.click_string("Always Dash")
    user.betterinput_with_sleep("esc:2", "250ms")

^inventory$: 
    user.game_stop()
    key("esc")
    user.click_string("Item")
    key("return")

^game$:
    # Press escape until the in-game menu (hamburger) button is visible, no need for
    # dack/track/quack
    user.conditional_image_button_press("escape", "look_outside_menu_button.png", 500, false)
