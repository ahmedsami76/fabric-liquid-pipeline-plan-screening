"""The three jobs in order, for the one local entry point and for the pipeline of notebooks alike."""
from __future__ import annotations

from . import job_casebook, job_screen, job_train
from .config import Config

ORDER = (("casebook", job_casebook.run), ("train", job_train.run), ("screen", job_screen.run))


def run_all(cfg: Config, store, say=None) -> dict:
    """Runs the casebook, train and screen jobs against one store and returns each job's summary."""
    out = {}
    for name, job in ORDER:
        out[name] = job(cfg, store)
        if say:
            say(name, out[name])
    return out
