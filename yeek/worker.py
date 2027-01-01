"""Lets web server threads run work on the main thread, one job at a time."""
import queue
from concurrent.futures import Future


class Worker:
    def __init__(self):
        self._jobs = queue.Queue()
        self._stopping = False

    def call(self, fn, *args):
        """Called from any other thread: run fn on the main thread and wait for its result."""
        future = Future()
        self._jobs.put((future, fn, args))
        try:
            return future.result()
        finally:
            del future  # or a failed job's error would keep its whole photo in memory

    def run(self) -> None:
        """Called on the main thread. Works through jobs until stop()."""
        while not self._stopping:
            try:
                # A short wait keeps Ctrl+C working on Windows.
                future, fn, args = self._jobs.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                future.set_result(fn(*args))
            except Exception as error:
                future.set_exception(error)
            del future, fn, args  # the same, while waiting for the next job

    def stop(self) -> None:
        self._stopping = True
