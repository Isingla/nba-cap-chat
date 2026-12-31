from .day import AskOwner, Done, Line, Now


def signing(line: Line, now: Now) -> Done:
    raise AskOwner("The job doesn't handle this kind of move yet")
