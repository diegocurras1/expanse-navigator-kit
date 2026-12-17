"""The private online copy (author's hosting) is not part of the kit."""


def __getattr__(name):
    raise RuntimeError("The private online copy (author's hosting) is not part of the kit.")
