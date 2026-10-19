from __future__ import annotations

import asyncio
import signal
from dataclasses import dataclass, field

import gi
from dbus_fast import BusType
from gi.events import GLibEventLoop

from batocera_common.dbus import Bus, DBusExported

from .service import OSDService

try:
    gi.require_version('Gdk', '4.0')
    gi.require_version('Gtk', '4.0')
    gi.require_version('GLib', '2.0')

    from gi.repository import GLib, Gtk
except ImportError, ValueError:
    raise


@dataclass(slots=True)
class Daemon:
    dbus_service: DBusExported[OSDService] | None = field(init=False, repr=False, default=None)

    __init_task: asyncio.Task[None] | None = field(init=False, repr=False, default=None)

    async def start(self) -> None:
        try:
            async with Bus(bus_type=BusType.SESSION) as bus:
                service = OSDService()

                self.dbus_service = bus.export('/org/batocera/OSD', service)

                await bus.request_name('org.batocera.OSD')

                try:
                    await asyncio.Event().wait()
                finally:
                    pass
        finally:
            pass

    def __run(self) -> None:
        self.__init_task = asyncio.create_task(self.start())

    def run(self) -> None:
        glib_loop = GLib.MainLoop()
        glib_context = glib_loop.get_context()

        GLib.idle_add(self.__run)

        with asyncio.Runner(loop_factory=lambda: GLibEventLoop(glib_context)) as runner:
            loop = runner.get_loop()

            assert isinstance(loop, GLibEventLoop)

            with loop:  # pyright: ignore
                Gtk.init()
                loop.add_signal_handler(signal.SIGINT, glib_loop.quit)
                loop.add_signal_handler(signal.SIGTERM, glib_loop.quit)
                try:
                    glib_loop.run()
                finally:
                    loop.remove_signal_handler(signal.SIGINT)
                    loop.remove_signal_handler(signal.SIGTERM)
