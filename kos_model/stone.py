from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Stone:
    health: int
    reward: int

    def __post_init__(self):
        if type(self.health) is not int or type(self.reward) is not int:
            raise TypeError("integer state required")
        if self.health < 0 or self.reward < 0:
            raise ValueError("nonnegative state required")


def strike(stone: Stone, server_damage: int) -> tuple[Stone, int]:
    """Pure state transition; caller must validate identity, range, cooldown and damage.

    Reward issued only on first transition to zero health. Durable exactly-once
    reward handling requires a later transactional server implementation.
    """
    if type(server_damage) is not int or server_damage <= 0:
        raise ValueError("positive integer damage required")
    if stone.health == 0:
        return stone, 0
    health = max(0, stone.health - server_damage)
    return replace(stone, health=health), stone.reward if health == 0 else 0
