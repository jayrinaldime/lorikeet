#!/usr/bin/env python3
"""Generate deploy/assets/AppIcon.icns from the SF Symbol `captions.bubble.fill`.

Requires macOS AppKit (PyObjC) and `iconutil`.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from AppKit import (
    NSBezierPath,
    NSBitmapImageRep,
    NSColor,
    NSCompositingOperationSourceOver,
    NSGradient,
    NSGraphicsContext,
    NSImage,
    NSImageSymbolConfiguration,
    NSMakeRect,
    NSPNGFileType,
    NSShadow,
    NSZeroRect,
)

SYMBOL_NAME = "captions.bubble.fill"
ICONSET_SIZES = [16, 32, 128, 256, 512]


def render_icon_png(px: int, out_path: Path) -> None:
    """Render a macOS-style rounded-square app icon PNG at ``px x px``."""
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, px, px, 8, 4, True, False, "NSCalibratedRGBColorSpace", 0, 0
    )
    rep.setSize_((px, px))

    ctx = NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.setCurrentContext_(ctx)

    # macOS Big Sur+ icon safe area (~80% of canvas) with rounded corners
    pad = px * 0.095
    side = px - 2 * pad
    radius = side * 0.225
    bg_rect = NSMakeRect(pad, pad, side, side)
    bg_path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        bg_rect, radius, radius
    )

    # Soft drop shadow
    if px >= 64:
        shadow = NSShadow.alloc().init()
        shadow.setShadowOffset_((0, -px * 0.015))
        shadow.setShadowBlurRadius_(px * 0.03)
        shadow.setShadowColor_(
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.0, 0.0, 0.0, 0.22)
        )
        shadow.set()
        NSColor.whiteColor().set()
        bg_path.fill()
        NSShadow.alloc().init().set()

    # Slate-blue gradient background matching the menu bar screenshot
    top_color = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.42, 0.50, 0.62, 1.0)
    bot_color = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.27, 0.34, 0.45, 1.0)
    gradient = NSGradient.alloc().initWithStartingColor_endingColor_(
        bot_color, top_color
    )
    gradient.drawInBezierPath_angle_(bg_path, 90.0)

    # Subtle inner highlight border
    NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 1.0, 1.0, 0.16).set()
    bg_path.setLineWidth_(max(1.0, px * 0.008))
    bg_path.stroke()

    # Crisp white SF Symbol with cutout caption lines matching the menu bar icon.
    base = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
        SYMBOL_NAME, "KokoroVoice"
    )
    if base is None:
        raise RuntimeError(f"SF Symbol not found: {SYMBOL_NAME}")

    point_size = side * 0.56
    mid_blue = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.33, 0.41, 0.53, 1.0)
    cfg = NSImageSymbolConfiguration.configurationWithPointSize_weight_(
        point_size, 0.0
    ).configurationByApplyingConfiguration_(
        NSImageSymbolConfiguration.configurationWithPaletteColors_(
            [mid_blue, NSColor.whiteColor()]
        )
    )
    sym = base.imageWithSymbolConfiguration_(cfg)
    sym_size = sym.size()
    # Fit proportionally inside 64% of the squircle
    max_dim = side * 0.64
    scale = min(max_dim / sym_size.width, max_dim / sym_size.height)
    dw = sym_size.width * scale
    dh = sym_size.height * scale
    dx = (px - dw) / 2.0
    dy = (px - dh) / 2.0 - side * 0.02

    sym.drawInRect_fromRect_operation_fraction_(
        NSMakeRect(dx, dy, dw, dh),
        NSZeroRect,
        NSCompositingOperationSourceOver,
        1.0,
    )

    NSGraphicsContext.restoreGraphicsState()
    data = rep.representationUsingType_properties_(NSPNGFileType, None)
    data.writeToFile_atomically_(str(out_path), True)


def build_icns(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kokoro-icon-") as tmp:
        iconset = Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        for size in ICONSET_SIZES:
            render_icon_png(size, iconset / f"icon_{size}x{size}.png")
            render_icon_png(size * 2, iconset / f"icon_{size}x{size}@2x.png")
        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset), "-o", str(dest)],
            check=True,
        )
        # Also save a 512px preview PNG next to it if needed
        preview = dest.with_suffix(".png")
        shutil.copy2(iconset / "icon_512x512.png", preview)
    return dest


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "assets" / "AppIcon.icns"
    build_icns(out)
    print(f"Generated {out}")
