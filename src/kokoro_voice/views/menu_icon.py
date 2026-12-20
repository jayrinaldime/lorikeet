"""SF Symbol status-item icon rendering for the macOS menu bar."""

from __future__ import annotations

from AppKit import (
    NSBezierPath,
    NSColor,
    NSCompositingOperationSourceOver,
    NSImage,
    NSZeroRect,
)

from ..models.prefs import DEFAULT_ICON

ICON_CHOICES: dict[str, str] = {  # label -> SF Symbol
    "Mouth": "mouth.fill",
    "Mouth (outline)": "mouth",
    "Sound wave": "waveform",
    "Speech bubble": "text.bubble.fill",
    "Quote bubble": "quote.bubble.fill",
    "Person talking": "person.wave.2.fill",
    "Captions": "captions.bubble.fill",
    "Microphone": "mic.fill",
    "Sparkles": "sparkles",
    "Speaker": "speaker.wave.2.fill",
}


def symbol(name: str):
    img = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
        name, "Kokoro TTS"
    )
    if img:
        img.setTemplate_(
            True
        )  # monochrome, follows light/dark menu bar like other icons
    return img


def render(name: str, state: str):
    """Template image for the status item. 'muted' = faded with a slash; 'off' = faded."""
    base = symbol(name) or symbol(DEFAULT_ICON)
    if base is None or state == "on":
        return base
    size = base.size()

    def draw(rect):
        base.drawInRect_fromRect_operation_fraction_(
            rect, NSZeroRect, NSCompositingOperationSourceOver, 0.4
        )
        if state == "muted":
            path = NSBezierPath.bezierPath()
            path.moveToPoint_((2, 2))
            path.lineToPoint_((rect.size.width - 2, rect.size.height - 2))
            path.setLineWidth_(1.6)
            NSColor.blackColor().set()
            path.stroke()
        return True

    img = NSImage.imageWithSize_flipped_drawingHandler_(size, False, draw)
    img.setTemplate_(True)
    return img
