"""One service per device, each owning its handle in its own thread.

motion (phase 2), sensor (phase 3), camera and recorder (phase 4), registration (phase 6).
Empty in phase 0. Services emit Qt signals carrying the frozen snapshots in core.models.
"""
