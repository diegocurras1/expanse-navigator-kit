"""Automatic GitHub backup is not part of the kit (use `git push`)."""


def __getattr__(name):
    raise RuntimeError("Automatic GitHub backup is not part of the kit (use `git push`).")
