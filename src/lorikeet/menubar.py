"""Compatibility shim — canonical module lives in ``lorikeet.controllers.menubar``."""

import sys

from .controllers import menubar as _impl

if __name__ == "__main__":
    _impl.configure_logging()
    _impl.LorikeetBar().run()
else:
    sys.modules[__name__] = _impl
