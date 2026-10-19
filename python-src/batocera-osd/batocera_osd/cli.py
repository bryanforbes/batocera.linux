from __future__ import annotations

from argparse import ArgumentParser, Namespace

from dbus_fast import BusType

from batocera_osd.proxies import OSD


def _daemon(args: Namespace, /) -> None:
    from .daemon import Daemon

    daemon = Daemon()
    daemon.run()


async def _display_message(proxy: OSD, args: Namespace, /) -> None:
    await proxy.call('DisplayMessage', args.message, args.color, args.font_size, args.duration)


async def _flash_screen(proxy: OSD, args: Namespace, /) -> None:
    await proxy.call('FlashColor', args.color)


async def _run_dbus_command(args: Namespace, /) -> None:
    from batocera_common.dbus import Bus

    async with Bus(bus_type=BusType.SESSION) as bus:
        osd_object = bus.get_object('org.batocera.OSD', '/org/batocera/OSD')
        proxy = osd_object.get_proxy(OSD)

        await args.dbus_handler(proxy, args)


def _handle_dbus_command(args: Namespace, /) -> None:
    try:
        import uvloop

        uvloop.run(_run_dbus_command(args))
    except KeyboardInterrupt:
        pass


def main() -> None:
    parser = ArgumentParser('Batocera OSD')
    subparsers = parser.add_subparsers(required=True)

    daemon_parser = subparsers.add_parser('daemon')
    daemon_parser.set_defaults(command_handler=_daemon)

    display_message_parser = subparsers.add_parser('display-message')
    display_message_parser.add_argument(
        'message',
    )
    display_message_parser.add_argument(
        '--color',
        default='',
    )
    display_message_parser.add_argument(
        '--font-size',
        type=int,
        default=0,
    )
    display_message_parser.add_argument(
        '--duration',
        type=float,
        default=0.0,
    )
    display_message_parser.set_defaults(command_handler=_handle_dbus_command, dbus_handler=_display_message)

    flash_screen_parser = subparsers.add_parser('flash-screen')
    flash_screen_parser.add_argument(
        '--color',
        default='',
    )
    flash_screen_parser.set_defaults(command_handler=_handle_dbus_command, dbus_handler=_flash_screen)

    args = parser.parse_args()
    args.command_handler(args)
