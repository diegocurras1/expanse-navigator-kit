"""Navigator Edition publishing is not part of the kit."""


def __getattr__(name):
    raise RuntimeError("Navigator Edition publishing is not part of the kit.")
