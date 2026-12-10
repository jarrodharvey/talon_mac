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

key(`):
    action_button = "return"
    image_name = "look_outside_chat.png"
    wait_time_ms = 4000
    press_while_image_present = true
    wait_before_ms = 1500
    stop_other_jobs_first = true
    initial_button = "return"
    press_final_button = ""
    flash_tolerance_ms = 3000
    user.conditional_image_button_press(action_button, image_name, wait_time_ms, press_while_image_present, wait_before_ms, stop_other_jobs_first, initial_button, press_final_button, flash_tolerance_ms)

^dang$: 
    user.game_stop()
    user.betterinput_with_sleep("down | return", "500ms")

^rang$: 
    user.game_stop()
    user.betterinput_with_sleep("right | return", "500ms")

^dack$: user.betterinput_with_sleep("esc:2", "500ms")
^quack$: user.betterinput_with_sleep("esc:4", "500ms")

^dub$: user.betterinput_with_sleep("return:2", "500ms")

^menu$: key("esc")

^save game$: 
    key("esc")
    sleep(2s)
    user.click_string("Save")
    user.click_string("File 1")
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
    

^game$:
    # Press escape until the in-game menu (hamburger) button is visible, no need for
    # dack/track/quack
    user.conditional_image_button_press("escape", "look_outside_menu_button.png", 500, false)
