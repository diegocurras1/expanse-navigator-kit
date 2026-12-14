"""The Muse app export is not part of the kit."""


def __getattr__(name):
    raise RuntimeError("The Muse app export is not part of the kit.")
