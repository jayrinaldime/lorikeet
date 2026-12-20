"""Compatibility shim — canonical module lives in ``kokoro_voice.controllers.menubar``."""

import sys

from .controllers import menubar as _impl

if __name__ == "__main__":
    _impl.configure_logging()
    _impl.KokoroBar().run()
else:
    sys.modules[__name__] = _impl
