import random

from talon import Module

mod = Module()


@mod.action_class
class Actions:
    def random_int(low: int, high: int) -> int:
        """Returns a random integer between low and high, inclusive of both ends"""
        return random.randint(low, high)
