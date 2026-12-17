"""Customer Migration Intelligence."""
from ._boot import active

__version__, _release = active()
if _release is not None:
    __path__.insert(0, _release)
