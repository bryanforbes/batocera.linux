from __future__ import annotations

import sys

import gi

from .window import OSDWindow

try:
    gi.require_version('Gdk', '4.0')
    gi.require_version('Gtk', '4.0')

    from gi.repository import GLib, Gtk
except ImportError, ValueError:
    raise


class OSDFlashWindow(OSDWindow):
    __gtype_name__ = 'OSDFlashWindow'

    def __init__(self, color: str) -> None:
        super().__init__(title='Batocera flash')

        css = Gtk.CssProvider()
        css.load_from_string(f"""\
osd-flash-window {{
    background-color: {color};
}}""")

        self.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_USER)

        if sys.platform == 'darwin':
            self.maximize()
        else:
            self.fullscreen()

    def on_surface_mapped(self) -> None:
        GLib.idle_add(self.destroy)


OSDFlashWindow.set_css_name('osd-flash-window')


def flash(color: str, /) -> None:
    win = OSDFlashWindow(color)
    win.set_visible(True)
