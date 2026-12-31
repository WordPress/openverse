from threading import Thread

from django.db import connections


def run_in_background(func, *args):
    """
    Run a function without making the response wait for it.

    This keeps the response time from revealing what the function finds or does.
    """

    def run():
        try:
            func(*args)
        finally:
            connections.close_all()

    Thread(target=run).start()
