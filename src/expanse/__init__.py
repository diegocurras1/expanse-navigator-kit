"""Expanse Navigator engine: quality framework, DCF framework, portfolio decisions."""

__version__ = "0.1.0"


def _fast_yaml() -> None:
    """Speed (2026-12-21): use libyaml's C loader for every yaml.safe_load in the package.

    Profiling showed ~55% of a post-run dashboard rebuild spent in the pure-Python YAML parser (2,600 loads). The C
    loader parses the same YAML 1.1 documents into the same Python objects; dumping is unchanged (comments preserved
    elsewhere by text edits). Falls back silently if libyaml is not compiled in.
    """
    try:
        import yaml
        if not getattr(yaml, "__with_libyaml__", False) or getattr(yaml, "_expanse_fast", False):
            return
        _CL = yaml.CSafeLoader

        def safe_load(stream):
            return yaml.load(stream, Loader=_CL)

        yaml.safe_load = safe_load
        yaml._expanse_fast = True
    except Exception:  # noqa: BLE001
        pass


_fast_yaml()
