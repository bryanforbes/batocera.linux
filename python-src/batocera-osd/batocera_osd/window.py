from __future__ import annotations

import gi

try:
    gi.require_version('Gtk', '4.0')
    gi.require_version('Gdk', '4.0')

    from gi.repository import Gdk, GObject, Gtk
except ImportError, ValueError:
    raise


class OSDWindow(Gtk.Window):
    __gtype_name__ = 'OSDWindow'

    def __init__(self, title: str | None = None) -> None:
        super().__init__(title=title, decorated=False)

        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self.__on_key_pressed)
        self.add_controller(keys)

        click = Gtk.GestureClick(button=0)
        click.connect('pressed', self.__on_button_pressed)
        self.add_controller(click)

    def destroy(self) -> None:
        try:
            super().destroy()
        except Exception:
            pass

    def __on_key_pressed(self, *args: object) -> bool:
        self.destroy()
        return True

    def __on_button_pressed(self, *args: object) -> None:
        self.destroy()

    def __on_surface_mapped(self, surface: Gdk.Surface, pspec: GObject.ParamSpec) -> None:
        if surface.get_mapped():
            self.on_surface_mapped()

    def on_realized(self, surface: Gdk.Surface) -> None: ...

    def on_surface_mapped(self) -> None: ...

    def do_realize(self) -> None:
        Gtk.Window.do_realize(self)

        surface = self.get_surface()
        assert surface is not None

        self.on_realized(surface)

        surface.connect('notify::mapped', self.__on_surface_mapped)
