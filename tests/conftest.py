import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
AUDIOBOOKS = ROOT / "tools" / "audiobooks"
for _p in (SRC, AUDIOBOOKS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# Stub heavy ML imports before server.py is imported so unit tests stay fast
# and never load the Kokoro-82M model or trigger PyTorch/spaCy startup.
if "kokoro" not in sys.modules:
    fake_kokoro = types.ModuleType("kokoro")

    class _FakePipeline:
        def __init__(self, *args, **kwargs):
            self.model = object()

        def __call__(self, *args, **kwargs):
            return []

    fake_kokoro.KPipeline = _FakePipeline
    sys.modules["kokoro"] = fake_kokoro
