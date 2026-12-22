"""Krita's colour API wrapped to 16-bit sRGB in and 16-bit sRGB out; every trap is handled here.

The traps (each checked against Krita's libkis source):
- a 16-bit colour with a wrong or missing profile name silently gets the *linear* sRGB profile;
- integer RGBA colours store their channels as BGRA, and setComponents() takes native order;
- setComponents() truncates (it does not round), so each value aims at the middle of its bin;
- the foreground colour is in the layer's space, so it is converted (a copy) before reading.
"""

PROFILE = "sRGB-elle-V2-srgbtrc.icc"
STEP = 65535  # the top of a 16-bit channel: the colours Krita is given and gives back


def write_foreground(view, rgb16):
    """Set Krita's foreground colour from a 16-bit sRGB triple. False if it could not be set."""
    if view is None:
        return False
    from krita import ManagedColor

    color = ManagedColor("RGBA", "U16", PROFILE)
    if (color.colorModel(), color.colorDepth(), color.colorProfile()) != ("RGBA", "U16", PROFILE):
        return False
    r, g, b = rgb16
    color.setComponents([(b + 0.5) / STEP, (g + 0.5) / STEP, (r + 0.5) / STEP, 1.0])
    view.setForeGroundColor(color)
    return True


def read_foreground(view):
    """Krita's foreground colour as a 16-bit sRGB triple; None if it cannot be read."""
    color = view.foregroundColor() if view is not None else None
    if color is None or not color.setColorSpace("RGBA", "U16", PROFILE):
        return None
    r, g, b, _ = color.componentsOrdered()
    return tuple(round(min(1.0, max(0.0, v)) * STEP) for v in (r, g, b))


def read_background(view):
    """Krita's background colour as a 16-bit sRGB triple; None if it cannot be read."""
    color = view.backgroundColor() if view is not None else None
    if color is None or not color.setColorSpace("RGBA", "U16", PROFILE):
        return None
    r, g, b, _ = color.componentsOrdered()
    return tuple(round(min(1.0, max(0.0, v)) * STEP) for v in (r, g, b))
