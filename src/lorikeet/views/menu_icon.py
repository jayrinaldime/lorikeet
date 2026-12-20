"""Official Lorikeet template icon rendering for the macOS menu bar."""

from __future__ import annotations

from pathlib import Path

from AppKit import (
    NSBezierPath,
    NSColor,
    NSCompositingOperationSourceOver,
    NSImage,
    NSZeroRect,
)

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
_TEMPLATE_1X = _ASSETS_DIR / "menubar-template.png"
_TEMPLATE_2X = _ASSETS_DIR / "menubar-template@2x.png"
_CACHE: dict[str, NSImage] = {}


def load_template():
    """Load the official monochrome Lorikeet menu bar template image."""
    img = None
    if _TEMPLATE_1X.exists() or _TEMPLATE_2X.exists():
        img = NSImage.alloc().initWithSize_((28, 18))
        for path in (_TEMPLATE_1X, _TEMPLATE_2X):
            if path.exists():
                src = NSImage.alloc().initWithContentsOfFile_(str(path))
                if src is not None:
                    for rep in src.representations():
                        img.addRepresentation_(rep)
        if not img.representations():
            img = None
    if img is None:
        img = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            "waveform", "Lorikeet"
        )
    if img is not None:
        img.setSize_((28, 18))
        img.setTemplate_(True)
        img.setAccessibilityDescription_("Lorikeet")
    return img


def render(state: str):
    """Template image for the status item. 'muted' = faded with a slash; 'off' = faded."""
    if state in _CACHE:
        return _CACHE[state]
    base = load_template()
    if base is None or state == "on":
        if base is not None:
            _CACHE[state] = base
        return base
    size = base.size()

    def draw(rect):
        base.drawInRect_fromRect_operation_fraction_(
            rect, NSZeroRect, NSCompositingOperationSourceOver, 0.4
        )
        if state == "muted":
            path = NSBezierPath.bezierPath()
            path.moveToPoint_((4, 2))
            path.lineToPoint_((rect.size.width - 4, rect.size.height - 2))
            path.setLineWidth_(1.8)
            NSColor.blackColor().set()
            path.stroke()
        return True

    img = NSImage.imageWithSize_flipped_drawingHandler_(size, False, draw)
    img.setTemplate_(True)
    img.setAccessibilityDescription_("Lorikeet")
    _CACHE[state] = img
    return img
