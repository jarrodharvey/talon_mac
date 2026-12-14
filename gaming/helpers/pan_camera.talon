tag: user.pan_camera
mode: user.game
-

^<user.arrow_keys> [<number>]$: user.diagonal(arrow_keys, arrow_keys, number or 1, "False")
^<user.arrow_keys> twice$: user.diagonal(arrow_keys, arrow_keys, 2, "False")
^(northeast | next) [<number>]$: user.diagonal("up", "right", number or 1, "False")
^(southeast | socks) [<number>]$: user.diagonal("right", "down", number or 1, "False")
^(northwest | now) [<number>]$: user.diagonal("up", "left", number or 1, "False")
^(southwest | swish) [<number>]$: user.diagonal("left", "down", number or 1, "False")

^(northeast | next) twice$: user.diagonal("up", "right", 2, "False")
^(southeast | socks) twice$: user.diagonal("right", "down", 2, "False")
^(northwest | now) twice$: user.diagonal("up", "left", 2, "False")
^(southwest | swish) twice$: user.diagonal("left", "down", 2, "False")