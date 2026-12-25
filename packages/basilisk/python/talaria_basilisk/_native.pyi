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

class Craft:
    def __init__(
        self,
        *,
        dry_mass_kg: float,
        inertia_kg_m2: Sequence[float],
        gravity_m_s2: Sequence[float] | None,
        planet_mu_m3_s2: float | None,
        time_ns: int,
        position_m: Sequence[float],
        velocity_m_s: Sequence[float],
        mass_kg: float,
        sigma: Sequence[float],
        omega_rad_s: Sequence[float],
    ) -> None: ...
    def step(
        self,
        force_body_n: Sequence[float],
        torque_body_n_m: Sequence[float],
        flow_kg_s: float,
        until_ns: int,
    ) -> tuple[int, list[float], list[float], float, list[float], list[float]]: ...

class Body:
    position_m: list[float]
    quaternion: list[float]
    velocity_m_s: list[float]
    omega_rad_s: list[float]

class Totals:
    mass_kg: float
    centre_of_mass_m: list[float]
    momentum_n_s: list[float]
    angular_momentum_n_m_s: list[float]
    kinetic_j: float
    potential_j: float
    contacts: int
    contact_force_n: list[float]
    normal_force_n: float
    latch_force_n: list[float]

class Rope:
    length_m: float
    paid_m: float
    pull_n: float

class Scene:
    def __init__(
        self, model: str, *, gravity_m_s2: Sequence[float], step_ns: int, sites: Sequence[str]
    ) -> None: ...
    @staticmethod
    def in_orbit(
        model: str,
        *,
        orbit: tuple[float, Sequence[float], Sequence[float]],
        step_ns: int,
        sites: Sequence[str],
        motors: Sequence[str],
    ) -> Scene: ...
    @property
    def origin(self) -> tuple[list[float], list[float]] | None: ...
    @property
    def time_ns(self) -> int: ...
    def set_velocity(
        self, body: str, velocity_m_s: Sequence[float], omega_rad_s: Sequence[float]
    ) -> None: ...
    def push(self, site: str, force_n: Sequence[float], torque_n_m: Sequence[float]) -> None: ...
    def drive(self, joint: str, effort: float) -> None: ...
    def fly_in(
        self,
        site: str,
        air: tuple[float, float, Sequence[float], float, float],
        slices: Sequence[Sequence[float]],
        plates: Sequence[
            tuple[Sequence[float], Sequence[float], Sequence[float], Sequence[float], float]
        ],
    ) -> None: ...
    def set_plate(self, plate: int, angle_rad: float) -> None: ...
    def air_load(self) -> tuple[list[float], list[float]]: ...
    def burn(self, body: str, flow_kg_s: float) -> None: ...
    def hold_in_tank(
        self, body: str, joint: str, kg_per_m: float, bottom_m: float, top_m: float
    ) -> None: ...
    def pipe(self, from_: str, to: str, through: Sequence[str], /) -> int: ...
    def pump(self, pipe: int, flow_kg_s: float, over_ns: int) -> None: ...
    def rope(
        self, tendon: str, stiffness_n: float, damping_n_s: float, paid_m: float
    ) -> int: ...
    def pay_out(
        self, rope: int, by_m: float, over_ns: int, gathering_ns: int, slowing_ns: int
    ) -> None: ...
    def cut(self, rope: int) -> None: ...
    def rope_state(self, rope: int) -> Rope: ...
    def mass(self, name: str) -> float: ...
    def set_step(self, step_ns: int) -> None: ...
    def latch(self, name: str, closed: bool) -> None: ...
    def advance(self, until_ns: int) -> None: ...
    def body(self, name: str) -> Body: ...
    def joint(self, name: str) -> float: ...
    def touch(self, on: str, *, by: str) -> tuple[list[float], float]: ...
    def totals(self) -> Totals: ...
