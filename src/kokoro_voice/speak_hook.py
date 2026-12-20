"""Compatibility shim — canonical module lives in ``kokoro_voice.controllers.speak_hook``."""

import sys

from .controllers import speak_hook as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
