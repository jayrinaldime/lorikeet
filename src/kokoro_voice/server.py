"""Compatibility shim — canonical module lives in ``kokoro_voice.controllers.server``."""

import sys

from .controllers import server as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
