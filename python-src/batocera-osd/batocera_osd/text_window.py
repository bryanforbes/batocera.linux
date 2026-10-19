from __future__ import annotations

import os
import sys

import gi

from .window import OSDWindow

try:
    gi.require_version('Gdk', '4.0')
    gi.require_version('Gtk', '4.0')

    from gi.repository import Gdk, GLib, GObject, Gtk, Pango
except ImportError, ValueError:
    raise


def _get_primary_geometry(surface: Gdk.Surface | None) -> tuple[int, int, int, int]:
    if surface is not None:
        display = Gdk.Display.get_default()
        mon = None

        if display is None:
            mon = None
        else:
            mon = display.get_monitor_at_surface(surface)

            if mon is None:
                monitors = display.get_monitors()
                mon = monitors.get_item(0) if monitors.get_n_items() else None

        if mon and hasattr(mon, 'get_geometry'):
            g = mon.get_geometry()

            if g.height > g.width:
                (g.width, g.height) = (g.height, g.width)  # some handhelds

            return g.x, g.y, g.width, g.height

    return (0, 0, 1280, 720)


@Gtk.Template(
    string="""\
<interface>
  <template class="OSDTextWindow" parent="OSDWindow">
    <child>
      <object class="GtkRevealer" id="revealer">
        <property name="css-name">osd-text-revealer</property>
        <property name="transition-type">none</property>
        <property name="transition-duration">0</property>
        <property name="reveal-child">TRUE</property>
        <property name="hexpand">TRUE</property>
        <property name="vexpand">TRUE</property>
        <child>
          <object class="GtkBox" id="box">
            <property name="css-name">osd-text-box</property>
            <property name="orientation">vertical</property>
            <property name="hexpand">TRUE</property>
            <property name="vexpand">TRUE</property>
            <property name="margin-top">2</property>
            <property name="margin-bottom">2</property>
            <property name="margin-start">12</property>
            <property name="margin-end">12</property>
            <child>
              <object class="GtkLabel" id="label">
                <property name="label"
                          bind-source="OSDTextWindow"
                          bind-property="text"
                          bind-flags="sync-create" />
                <property name="attributes"
                          bind-source="OSDTextWindow"
                          bind-property="pango-attrs"
                          bind-flags="sync-create" />
                <property name="justify">center</property>
                <property name="halign">center</property>
                <property name="valign">center</property>
                <property name="vexpand">TRUE</property>
                <property name="wrap">TRUE</property>
                <property name="wrap-mode">word-char</property>
                <property name="max-width-chars">256</property>
                <property name="css-name">osd-text-label</property>
              </object>
            </child>
          </object>
        </child>
      </object>
    </child>
  </template>
</interface>
"""
)
class OSDTextWindow(OSDWindow):
    __gtype_name__ = 'OSDTextWindow'

    _font_size: int
    _duration: float

    revealer: Gtk.Revealer = Gtk.Template.Child(name='revealer')
    box: Gtk.Box = Gtk.Template.Child(name='box')
    label: Gtk.Label = Gtk.Template.Child(name='label')

    text = GObject.Property(type=str, default='')
    pango_attrs = GObject.Property(type=Pango.AttrList, default=None)

    def __init__(self, text: str, text_color: str, font_size: int, duration: float, /) -> None:
        super().__init__(title='Batocera OSD')

        self._font_size = font_size
        self._duration = duration

        self.text = text

        pango_attrs = Pango.AttrList()
        pango_attrs.insert(Pango.attr_size_new(int(font_size * Pango.SCALE)))
        self.pango_attrs = pango_attrs

        css = Gtk.CssProvider()
        css.load_from_string(
            f"""\
osd-text-window {{ background-color: transparent; }}
osd-text-box {{ background-color: transparent; }}
osd-text-label {{ color: {text_color}; }}
"""
        )

        self.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.box.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.label.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_USER)

    def on_realized(self, surface: Gdk.Surface) -> None:
        out_x, out_y, out_w, _ = _get_primary_geometry(surface)
        height_px = max(12, self._font_size + 10)

        self.set_default_size(out_w, height_px)

        self.revealer.set_size_request(out_w, height_px)
        self.box.set_size_request(out_w, height_px)

        if not os.environ.get('WAYLAND_DISPLAY') and sys.platform != 'darwin':
            # X11: manual positioning required

            from gi.repository import GdkX11
            from Xlib import X
            from Xlib.display import Display

            assert isinstance(surface, GdkX11.X11Surface)

            # Ensure GTK's window creation has reached the X server.
            gdk_display = self.get_display()
            gdk_display.sync()

            display = Display(gdk_display.get_name())

            width = out_w
            x = out_x + (out_w - width) // 2
            y = out_y + 2

            try:
                window = display.create_resource_object('window', surface.get_xid())
                window.change_attributes(override_redirect=True)
                window.configure(x=max(0, x), y=max(0, y), stack_mode=X.Above)

                # Finish these requests before GTK proceeds with mapping.
                display.sync()
            finally:
                display.close()

            self.set_default_size(width, height_px)

    def on_surface_mapped(self) -> None:
        total_ms = max(300, int(self._duration * 1000))
        fade_ms = min(300, total_ms)

        GLib.timeout_add(max(1, total_ms - fade_ms), self.__fade_out, fade_ms)

    def __on_fade_out_complete(self, revealer: Gtk.Revealer, _param: GObject.ParamSpec) -> None:
        if not revealer.props.child_revealed:
            self.destroy()

    def __fade_out(self, fade_ms: int) -> None:
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.CROSSFADE)
        self.revealer.set_transition_duration(fade_ms)
        self.revealer.connect('notify::child-revealed', self.__on_fade_out_complete)
        self.revealer.set_reveal_child(False)


OSDTextWindow.set_css_name('osd-text-window')


def display_text(text: str, text_color: str, font_size: int, duration: float, /) -> None:
    win = OSDTextWindow(text, text_color, font_size, duration)
    win.set_visible(True)
