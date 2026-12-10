from talon import Context

# Show a gamepad icon in the talon_hud mode indicator while in user.game mode.
# The icon itself lives in talon_hud/themes/_base_theme/images/user.game_icon.png
# (a copy of the bundled user.gaming_icon.png) - recreate it after a talon_hud reinstall.
ctx = Context()
ctx.matches = """
tag: user.talon_hud_available
"""


@ctx.action_class("user")
class UserActions:
    def hud_get_status_modes() -> list[str]:
        # sleep before user.game so a slept game session shows the sleep icon
        return ["dictation", "command", "sleep", "user.game"]
