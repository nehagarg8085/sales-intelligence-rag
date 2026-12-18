import threading
from contextlib import contextmanager

MAX_CONCURRENT = 2
MAX_WAITING = 2

# Four total admitted requests:
# 2 executing + up to 2 waiting
capacity = threading.BoundedSemaphore(
    MAX_CONCURRENT + MAX_WAITING
)

# Only two can execute at once
execution_slots = threading.Semaphore(MAX_CONCURRENT)


class ServerBusyError(Exception):
    pass


@contextmanager
def admission_slot():
    # Reject immediately when all admission slots are occupied.
    if not capacity.acquire(blocking=False):
        raise ServerBusyError("Server is busy")

    try:
        # Admitted requests wait briefly for execution capacity.
        if not execution_slots.acquire(timeout=5):
            raise ServerBusyError("Queue wait timed out")

        try:
            yield
        finally:
            execution_slots.release()
    finally:
        capacity.release()