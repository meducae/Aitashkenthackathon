"""Random streams. Each model component draws from its own `numpy.random.SeedSequence` child, addressed by a fixed
spawn key, so:

  * a baseline and its scenario share common random numbers: they are simulated in the same engine call and every
    daily draw is made once and broadcast to both variants;
  * adding a shock or a mechanism never shifts another component's draws (a component's stream depends only on the
    run seed, the replicate and the component's name);
  * identical seed, spec and parameters give identical output (tested with hashes).

Run-level streams (population, mechanism plans) do not depend on the replicate, so every replicate simulates the same
virtual market and the same planned events; replicate-level streams (external factors, prices, demand) differ.
Detector development and test splits derive their scenario seeds from disjoint spawn keys (split_seed)."""

from __future__ import annotations

import numpy as np

RUN_COMPONENTS = (
    "population",
    "coordination",
    "jumps",
    "promotion",
    "missing",
    "missing_sparse",
    "mismatch",
    "contamination",
    "structure",
    "ownership",
)
REPLICATE_COMPONENTS = ("fx", "fuel", "import", "wholesale", "pricing", "demand")
SPLITS = {"development": 0, "test": 1}


def _key(name: str) -> int:
    # Stable small integer per component name (not Python's randomized hash).
    return int.from_bytes(name.encode("utf-8")[:8].ljust(8, b"\0"), "little") % (2**31)


def run_stream(seed: int, component: str) -> np.random.Generator:
    if component not in RUN_COMPONENTS:
        raise KeyError(component)
    return np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(0, _key(component))))


def replicate_stream(seed: int, replicate: int, component: str) -> np.random.Generator:
    if component not in REPLICATE_COMPONENTS:
        raise KeyError(component)
    return np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(1, replicate, _key(component))))


def split_seed(base_seed: int, split: str, index: int) -> int:
    """Scenario seed for detector evaluation: development and test seeds come from disjoint spawn keys."""
    state = np.random.SeedSequence(base_seed, spawn_key=(2, SPLITS[split], index)).generate_state(
        2, np.uint32
    )
    return int(state[0]) << 32 | int(state[1])
