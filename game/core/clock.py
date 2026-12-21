"""Fixed-timestep clock.

Time is kept in whole nanoseconds, so ticks never drift from rounding.
"""

NS_PER_SECOND = 1_000_000_000
TICK_RATE = 20


class FixedClock:
    """Turns irregular frame times into a steady stream of logic ticks."""

    def __init__(self, tick_rate: int = TICK_RATE, max_frame_ns: int = NS_PER_SECOND // 4):
        if tick_rate <= 0 or NS_PER_SECOND % tick_rate:
            raise ValueError("tick_rate must divide one second evenly")
        self.tick_ns = NS_PER_SECOND // tick_rate
        # Longest frame we will simulate. Anything beyond it (a dragged window,
        # a sleeping laptop) is dropped instead of causing a burst of ticks.
        self.max_frame_ns = max_frame_ns
        self.accumulator_ns = 0
        self.total_ticks = 0

    def advance(self, elapsed_ns: int) -> int:
        """Add one frame's elapsed time and return how many ticks to run now."""
        self.accumulator_ns += max(0, min(elapsed_ns, self.max_frame_ns))
        ticks, self.accumulator_ns = divmod(self.accumulator_ns, self.tick_ns)
        self.total_ticks += ticks
        return ticks

    @property
    def alpha(self) -> float:
        """How far we are between the last tick and the next one, in [0, 1)."""
        return self.accumulator_ns / self.tick_ns
