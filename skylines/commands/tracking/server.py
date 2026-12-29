from __future__ import print_function

import sys
import click

from skylines.app import create_app
from skylines.tracking.server import TrackingServer


class Server(object):
    """ Runs the live tracking UDP server """

    def run(self):
        print("Receiving datagrams on :5597")
        sys.stdout.flush()
        server = TrackingServer(":5597")
        server.init_app(create_app())
        server.serve_forever()


server_command = click.Command(
    "runserver",
    callback=Server().run,
    help=Server.__doc__,
)
