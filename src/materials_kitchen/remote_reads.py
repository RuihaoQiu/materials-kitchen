"""Which commands may read an attempt's run folder on the cluster."""

import re

# Programs that only read; a read runs one of them, unpiped, inside the attempt's run folder.
READ_PROGRAMS = ("grep", "tail", "head", "wc", "ls", "sha256sum")
# An absolute or home path, also after an option (-f/etc/x, --file=/etc/x), or a .. segment.
OUTSIDE_RUN = re.compile(r"^(?:-[A-Za-z]*)?[/~]|=[/~]|(?:^|/)\.\.(?:/|$)")


def check_read(command: list[str]) -> None:
    if not command or command[0] not in READ_PROGRAMS:
        raise ValueError(
            f"a remote read runs one of {', '.join(READ_PROGRAMS)}; to read a whole file, "
            "copy it back with `mk collect`"
        )
    for argument in command[1:]:
        if OUTSIDE_RUN.search(argument):
            raise ValueError(f"{argument!r} leaves the run folder; use a path inside it")
        if argument.rsplit("/", 1)[-1] == "POTCAR":
            raise ValueError("POTCARs are licensed; their TITEL lines are in the submit entry")
