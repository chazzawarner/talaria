from collections.abc import Sequence

BASILISK_COMMIT: str
MAX_STEP_NS: int

class Lander:
    def __init__(
        self,
        *,
        dry_mass_kg: float,
        min_thrust_n: float,
        max_thrust_n: float,
        isp_s: float,
        thrust_scale: float,
        gravity_m_s2: Sequence[float],
        time_ns: int,
        position_m: Sequence[float],
        velocity_m_s: Sequence[float],
        mass_kg: float,
    ) -> None: ...
    def advance(
        self, force_n: Sequence[float], until_ns: int
    ) -> tuple[int, list[float], list[float], float, list[float], bool, str]: ...
