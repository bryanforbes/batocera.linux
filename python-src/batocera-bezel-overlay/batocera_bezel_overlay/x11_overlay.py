# This file is part of The Batocera Linux Distribution (https://batocera.org).
# Copyright (c) 2026 The Batocera Team.
#
# The Batocera Linux Distribution is free software: you can redistribute it
# and/or modify it under the terms of the GNU Lesser General Public License
# as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# The Batocera Linux Distribution is distributed in the hope that it will be
# useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU Lesser
# General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with The Batocera Linux Distribution. If not, see
# <https://www.gnu.org/licenses/>.
#
# YOU MUST RETAIN THE LICENSE AND COPYRIGHT NOTICES ABOVE IN ANY
# REDISTRIBUTED VERSION OF THIS FILE.

from __future__ import annotations

import logging
import sys

import gi
from Xlib import X
from Xlib.display import Display

from batocera_bezel_overlay.overlay import Overlay

try:
    gi.require_version('GdkX11', '4.0')

    from gi.repository import GdkX11
except (ImportError, ValueError) as exc:
    print('Error: Dependencies not met.', exc)
    sys.exit(1)


_log = logging.getLogger(__name__)


class X11Overlay(Overlay):
    """Specialized Overlay for X11/Openbox environments."""

    __gtype_name__ = 'X11Overlay'

    def do_realize(self) -> None:
        Overlay.do_realize(self)

        _log.debug('Initializing X11/Openbox window attributes...')

        surface = self.get_surface()
        assert isinstance(surface, GdkX11.X11Surface)

        # Ensure GTK's window creation has reached the X server.
        gdk_display = self.get_display()
        gdk_display.sync()

        display = Display(gdk_display.get_name())

        try:
            window = display.create_resource_object('window', surface.get_xid())
            window.change_attributes(override_redirect=True)
            window.configure(x=0, y=0, stack_mode=X.Above)

            # Finish these requests before GTK proceeds with mapping.
            display.sync()
        finally:
            display.close()
