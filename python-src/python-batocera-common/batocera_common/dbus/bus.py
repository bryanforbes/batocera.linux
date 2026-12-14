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
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING, Any, Self

from dbus_fast import BusType, ErrorType, Message, MessageType, NameFlag, RequestNameReply
from dbus_fast.aio import MessageBus

from .exported import DBusExported
from .proxy import DBusObjectProxy  # pyrefly: ignore[import-cycle]
from .service import Service

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import TracebackType

_logger = logging.getLogger(__name__)


class _BusState(Enum):
    NEW = auto()
    CONNECTING = auto()
    CONNECTED = auto()
    DISCONNECTING = auto()
    CLOSED = auto()


@dataclass(slots=True)
class Bus:
    """A single-use connection whose lifecycle is controlled by one owner."""

    bus_type: BusType = field(default=BusType.SYSTEM, kw_only=True)

    __message_bus: MessageBus = field(init=False)
    __state: _BusState = field(init=False, default=_BusState.NEW)

    @property
    def connected(self) -> bool:
        return self.__state is _BusState.CONNECTED and self.__message_bus.connected

    @property
    def connecting(self) -> bool:
        return self.__state is _BusState.CONNECTING

    @property
    def disconnecting(self) -> bool:
        return self.__state is _BusState.DISCONNECTING

    def __post_init__(self) -> None:
        self.__message_bus = MessageBus(bus_type=self.bus_type)

    async def request_name(self, name: str) -> None:
        if not self.connected:
            raise RuntimeError('Bus is not connected')

        reply = await self.__message_bus.request_name(name, flags=NameFlag.DO_NOT_QUEUE)

        if reply not in {RequestNameReply.PRIMARY_OWNER, RequestNameReply.ALREADY_OWNER}:
            raise RuntimeError(f'Failed to acquire D-Bus name {name!r}: {reply.name}')

    async def connect(self) -> None:
        if self.connected:
            return

        if self.__state is _BusState.CONNECTED:
            raise RuntimeError('Bus connection was lost; create a new Bus')

        if self.__state is _BusState.CLOSED:
            raise RuntimeError('Bus is closed; create a new Bus')

        if self.__state is not _BusState.NEW:
            raise RuntimeError('Cannot connect while a Bus lifecycle operation is in progress')

        self.__state = _BusState.CONNECTING
        try:
            await self.__message_bus.connect()
        except BaseException:
            self.__state = _BusState.CLOSED
            self.__message_bus.disconnect()
            raise

        self.__state = _BusState.CONNECTED

    async def disconnect(self) -> None:
        if self.connecting or self.disconnecting:
            raise RuntimeError('Cannot disconnect while a Bus lifecycle operation is in progress')

        if self.__state is _BusState.CLOSED:
            return

        was_new = self.__state is _BusState.NEW
        self.__state = _BusState.DISCONNECTING
        try:
            self.__message_bus.disconnect()
            if was_new:
                return

            # Finish cleanup before returning cancellation to the owner.
            shutdown = asyncio.create_task(self.__message_bus.wait_for_disconnect())
            cancellation: asyncio.CancelledError | None = None
            while not shutdown.done():
                try:
                    await asyncio.shield(shutdown)
                except asyncio.CancelledError as error:
                    cancellation = error

            shutdown.result()
            if cancellation is not None:
                raise cancellation
        finally:
            self.__state = _BusState.CLOSED

    async def __aenter__(self) -> Self:
        await self.connect()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
        /,
    ) -> None:
        try:
            await self.disconnect()
        except Exception:
            _logger.exception('Failed to clean up D-Bus during context exit')

    def export[S: Service](self, path: str, object: S, /) -> DBusExported[S]:
        exported = DBusExported(path, object)
        self.__message_bus.export(exported.path, exported.service)
        return exported

    def unexport(self, exported: DBusExported[Any], /) -> None:
        self.__message_bus.unexport(exported.path, exported.service)

    def get_object(self, bus_name: str, path: str, /) -> DBusObjectProxy:
        return DBusObjectProxy(self, bus_name, path)

    async def _call(self, message: Message, /) -> Message:
        return await self.__message_bus.call(message)

    def _matches_sender(self, name: str, sender: str | None, /) -> bool:
        return sender is not None and (sender == name or sender == self.__message_bus._name_owners.get(name))  # pyrefly: ignore[protected-access]

    def _subscribe_signal(self, name: str, rule: str, handler: Callable[[Message], None], /) -> None:
        self.__track_name_owner(name)
        self.__message_bus._add_match_rule(rule)  # pyrefly: ignore[protected-access]
        self.__message_bus.add_message_handler(handler)

    def _unsubscribe_signal(self, rule: str, handler: Callable[[Message], None], /) -> None:
        self.__message_bus._remove_match_rule(rule)  # pyrefly: ignore[protected-access]
        self.__message_bus.remove_message_handler(handler)

    def __track_name_owner(self, name: str, /) -> None:
        if name.startswith(':') or name == 'org.freedesktop.DBus':
            return

        bus = self.__message_bus
        bus._init_high_level_client()  # pyrefly: ignore[protected-access]

        def owner_received(reply: Message | None, error: Exception | None) -> None:
            if reply is not None:
                if reply.message_type == MessageType.METHOD_RETURN and reply.signature == 's':
                    bus._name_owners[name] = reply.body[0]  # pyrefly: ignore[protected-access]
                    return
                if reply.error_name == ErrorType.NAME_HAS_NO_OWNER.value:
                    bus._name_owners.pop(name, None)  # pyrefly: ignore[protected-access]
                    return

            _logger.warning(
                'Could not resolve D-Bus owner of %s: %s',
                name,
                error or (reply and reply.error_name) or 'unexpected reply',
            )

        # Resolve the initial owner before installing the signal match. The reply
        # callback updates the cache before the bus dispatches the next message.
        bus._call(  # pyrefly: ignore[protected-access]
            Message(
                destination='org.freedesktop.DBus',
                path='/org/freedesktop/DBus',
                interface='org.freedesktop.DBus',
                member='GetNameOwner',
                signature='s',
                body=[name],
            ),
            owner_received,
        )
