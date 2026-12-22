try:
    from krita import Krita, DockWidgetFactory, DockWidgetFactoryBase
except ImportError as e:
    # Outside Krita (the tests) there is no krita module, or only a folder of that name (tests/krita,
    # which unittest puts on the path): both leave `e.path` empty. A krita module that is there but
    # lacks a name has a path, and is a real error.
    if e.name != "krita" or e.path is not None:
        raise
else:
    from .docker import Docker
    from .extension import OKPickerExtension

    Krita.instance().addExtension(OKPickerExtension(Krita.instance()))
    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory("ok_picker", DockWidgetFactoryBase.DockPosition.DockRight, Docker)
    )
