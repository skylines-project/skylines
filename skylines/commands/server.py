import click
from skylines.app import create_combined_app


@click.command("runserver")
@click.option("-t", "--host", default="0.0.0.0", show_default=True)
@click.option("-p", "--port", default=5000, show_default=True)
@click.option("--threaded", is_flag=True)
@click.option("--processes", default=1, show_default=True)
@click.option("--passthrough-errors", is_flag=True)
@click.option("-d", "--no-debug", is_flag=True, help="Disable the debugger")
@click.option("-r", "--no-reload", is_flag=True, help="Disable the reloader")
def runserver_command(
    host, port, threaded, processes, passthrough_errors, no_debug, no_reload
):
    """Runs the Flask development server i.e. app.run()"""
    app = create_combined_app()
    app.run(
        host=host,
        port=port,
        debug=not no_debug,
        use_debugger=not no_debug,
        use_reloader=not no_reload,
        threaded=threaded,
        processes=processes,
        passthrough_errors=passthrough_errors,
    )
