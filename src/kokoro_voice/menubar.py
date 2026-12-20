"""Compatibility shim — canonical module lives in ``kokoro_voice.controllers.menubar``."""

import logging
import sys

from .controllers import menubar as _impl

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _impl.KokoroBar().run()
else:
    sys.modules[__name__] = _impl
