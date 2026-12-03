"""Seeded random numbers that are the same on every computer and under every version of numpy.

numpy's own generators promise a stable stream only within a version. The casebook is generated locally and again
inside a Fabric notebook, under another numpy, and the two have to agree. So every random number here is a pure
function of (seed, stream name, index): a 64-bit hash, SplitMix64, done in whole-number arithmetic that is exact
everywhere. A draw does not depend on how many draws were made before it, which also means that one case's noise is
the same whether the case is generated alone or among a thousand others.

Uniform numbers are exact. Normal numbers go through log and cos (Box-Muller), where two computers may differ in
the last bit of a floating-point number; nothing in the lab compares such values bit for bit.
"""
from __future__ import annotations

import hashlib

import numpy as np

_GOLDEN = np.uint64(0x9E3779B97F4A7C15)
_M1 = np.uint64(0xBF58476D1CE4E5B9)
_M2 = np.uint64(0x94D049BB133111EB)
_S30, _S27, _S31, _S11 = np.uint64(30), np.uint64(27), np.uint64(31), np.uint64(11)
_TWO53 = float(1 << 53)


def stream_key(seed: int, stream: str) -> np.uint64:
    """A 64-bit key for a named stream of a seed. Exact: it comes from SHA-256."""
    digest = hashlib.sha256(f"{int(seed)}|{stream}".encode("utf-8")).digest()
    return np.uint64(int.from_bytes(digest[:8], "big"))


def _mix(values: np.ndarray) -> np.ndarray:
    with np.errstate(over="ignore"):
        values = (values ^ (values >> _S30)) * _M1
        values = (values ^ (values >> _S27)) * _M2
        return values ^ (values >> _S31)


def bits(seed: int, stream: str, index) -> np.ndarray:
    """64 random bits for every index of a stream, as an array of uint64 of the index's shape."""
    index = np.atleast_1d(np.asarray(index, dtype=np.uint64))
    with np.errstate(over="ignore"):
        return _mix(stream_key(seed, stream) + (index + np.uint64(1)) * _GOLDEN)


def uniform(seed: int, stream: str, index) -> np.ndarray:
    """Numbers in [0, 1), one for every index."""
    return (bits(seed, stream, index) >> _S11).astype(np.float64) / _TWO53


def normal(seed: int, stream: str, index) -> np.ndarray:
    """Standard normal numbers, one for every index (Box-Muller on two exact uniforms)."""
    index = np.atleast_1d(np.asarray(index, dtype=np.uint64))
    with np.errstate(over="ignore"):
        first = uniform(seed, stream, index * np.uint64(2))
        second = uniform(seed, stream, index * np.uint64(2) + np.uint64(1))
    first = np.maximum(first, 1.0 / _TWO53)          # log(0) cannot happen
    return np.sqrt(-2.0 * np.log(first)) * np.cos(2.0 * np.pi * second)


def scalar_uniform(seed: int, stream: str, low: float = 0.0, high: float = 1.0) -> float:
    """One number in [low, high) for a stream that holds a single value."""
    return float(low + (high - low) * uniform(seed, stream, 0)[0])


def scalar_normal(seed: int, stream: str, mean: float = 0.0, sd: float = 1.0) -> float:
    return float(mean + sd * normal(seed, stream, 0)[0])


def order(seed: int, stream: str, count: int) -> list[int]:
    """The numbers 0..count-1 in a seeded random order. Exact: it sorts exact uniform numbers."""
    keys = bits(seed, stream, np.arange(count))
    return [int(position) for position in np.argsort(keys, kind="stable")]
