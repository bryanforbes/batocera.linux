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

import asyncio
import shutil
from typing import TYPE_CHECKING

import pytest
from dbus_fast import BusType, Message, Variant
from dbus_fast.aio import MessageBus

from batocera_common.dbus.bus import Bus
from batocera_common.dbus.proxies.upower_device import UPowerDevice

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@pytest.fixture
async def session_bus(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[str]:
    executable = shutil.which('dbus-daemon')
    if executable is None:
        pytest.skip('dbus-daemon is required for the session bus test')

    daemon = await asyncio.create_subprocess_exec(
        executable,
        '--session',
        '--nofork',
        '--address=unix:tmpdir=/tmp',
        '--print-address=1',
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        assert daemon.stdout is not None
        address = (await asyncio.wait_for(daemon.stdout.readline(), timeout=5)).decode().strip()
        assert address, 'dbus-daemon did not publish a socket address'
        monkeypatch.setenv('DBUS_SESSION_BUS_ADDRESS', address)
        yield address
    finally:
        if daemon.returncode is None:
            daemon.terminate()
        await daemon.wait()


@pytest.mark.parametrize('owned_at_subscription', [True, False], ids=['existing-owner', 'later-owner'])
async def test_property_watch_before_first_call(session_bus: str, owned_at_subscription: bool) -> None:
    name = 'org.freedesktop.UPower'
    path = '/org/freedesktop/UPower/devices/battery_BAT0'
    service = await MessageBus(bus_address=session_bus).connect()
    try:
        if owned_at_subscription:
            await service.request_name(name)

        async with Bus(bus_type=BusType.SESSION) as client:
            proxy = client.get_object(name, path).get_proxy(UPowerDevice)
            received: asyncio.Future[float | None] = asyncio.get_running_loop().create_future()
            unwatch = proxy.watch('Percentage', received.set_result)
            try:
                # Round-trip to the daemon to flush the match rule without calling the service.
                await client.request_name('org.batocera.TestSubscriber')
                if not owned_at_subscription:
                    await service.request_name(name)

                await service.send(  # pyright: ignore[reportUnknownMemberType]
                    Message.new_signal(
                        path,
                        'org.freedesktop.DBus.Properties',
                        'PropertiesChanged',
                        'sa{sv}as',
                        ['org.freedesktop.UPower.Device', {'Percentage': Variant('d', 42.0)}, []],
                    )
                )
                assert await asyncio.wait_for(received, timeout=2) == 42.0
            finally:
                unwatch()
    finally:
        service.disconnect()
        await service.wait_for_disconnect()
