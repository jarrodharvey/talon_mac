user.active_manual_game: look outside
mode: user.game
app: moonlight
-

settings():
    key_hold = 90
    user.super_click_duration = 0.75
    user.click_settle_delay = 300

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

key(`):
    user.conditional_image_button_press("return", "look_outside_chat.png", 4000, true, 1500, true, "return", "return", 3000)

^dang$: 
    user.game_stop()
    user.betterinput_with_sleep("down | return", "500ms")

^rang$: 
    user.game_stop()
    user.betterinput_with_sleep("right | return", "500ms")

^quack$: user.betterinput_with_sleep("esc:4", "500ms")

^menu$: key("esc")

^save game$: 
    key("esc")
    sleep(2s)
    user.click_string("Save")
    user.click_string("File 1")

^walk$: user.set_global_variable("repeat_button_speed", 750)
^jog$: user.set_global_variable("repeat_button_speed", 500)
^sprint$: user.set_global_variable("repeat_button_speed", 250)
^tiptoe$: user.set_global_variable("repeat_button_speed", 1000)