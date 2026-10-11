"""Close Django connections in the native executor thread that opened them."""

from functools import wraps

from django.db import close_old_connections, connections


def execute_tool_with_connection_cleanup(request, execute):
    close_old_connections()
    try:
        return execute(request)
    finally:
        connections.close_all()


def database_node(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        close_old_connections()
        try:
            return function(*args, **kwargs)
        finally:
            connections.close_all()

    return wrapped
