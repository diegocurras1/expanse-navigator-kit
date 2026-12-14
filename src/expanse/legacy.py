"""Read-time key map for files written before the 2026-12-14 rename (optionality -> speculative, breakout -> multibagger).

Dated runs are never rewritten. Anything that loads an old results.json / snapshot goes through `upgrade()`, which
renames keys recursively and maps the old sleeve value. New files are written with the new keys only.
"""
from __future__ import annotations

KEYS = {
    "breakout": "multibagger", "breakout_payoff": "multibagger_payoff", "breakout_probability": "multibagger_probability",
    "breakout_probability_justification": "multibagger_probability_justification", "breakout_p_prev": "multibagger_p_prev",
    "implied_breakout_p_for_hurdle": "implied_multibagger_p_for_hurdle",
    "implied_breakout_p_for_breakeven": "implied_multibagger_p_for_breakeven", "implied_breakout_p": "implied_multibagger_p",
    "breakouts_needed": "multibaggers_needed", "breakouts_needed_names": "multibaggers_needed_names",
    "p_breakouts": "p_multibaggers", "p_hurdle_given_breakouts": "p_hurdle_given_multibaggers",
    "optionality": "speculative", "optionality_steps": "speculative_steps",
}
VALUES = {"optionality": "speculative"}
_VALUE_KEYS = {"sleeve", "size_key", "median_outcome"}
_OUTCOME_VALUES = {"breakout": "multibagger"}


def upgrade(x):
    """Recursively rename legacy keys and legacy sleeve / outcome values. Idempotent."""
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            nk = KEYS.get(k, k) if isinstance(k, str) else k
            if nk in _VALUE_KEYS and isinstance(v, str):
                v = VALUES.get(v, _OUTCOME_VALUES.get(v, v))
            else:
                v = upgrade(v)
            if nk in out and nk != k:
                continue                      # a new key already present wins
            out[nk] = v
        return out
    if isinstance(x, list):
        return [upgrade(v) for v in x]
    return x
