tag: user.user_arrows
mode: user.game
-

hold <user.arrow_keys>:
    key("left:up")
    key("right:up")
    key("up:up")
    key("down:up")
    user.hold_arrow(arrow_keys)

stop: user.game_stop()

<user.arrow_keys>:
    user.game_stop()
    user.walk(arrow_keys)

<user.arrow_keys> twice:
    user.walk(arrow_keys)
    repeat(1)

<user.arrow_keys> <number_small>:
    user.game_stop()
    user.walk(arrow_keys)
    repeat(number_small - 1)

[move] <user.arrow_keys>: key(arrow_keys)

big <user.arrow_keys>:
    user.walk(arrow_keys)
    repeat(11)

spin <user.arrow_keys>:
    key(arrow_keys)
    sleep(500ms)
    key(arrow_keys)
