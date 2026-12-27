"""Laser Dashboard 3.0."""

__version__ = "0.1.0"


def _commit() -> str:
    """Short id of the git commit this folder is on ("" when it is not a git checkout). Read from .git, no git needed."""
    from pathlib import Path

    git = Path(__file__).resolve().parents[1] / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head[:7]
        ref = head[5:]
        if (git / ref).is_file():
            return (git / ref).read_text(encoding="utf-8").strip()[:7]
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + ref):
                return line[:7]
    except OSError:
        pass
    return ""


COMMIT = _commit()  # read once at the start: a later pull does not change the code that is running
