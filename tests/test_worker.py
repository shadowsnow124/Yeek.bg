import gc
import threading
import time
import unittest
import weakref

from yeek.worker import Worker


class Photo:
    pass


class WorkerTest(unittest.TestCase):
    def test_a_failed_job_does_not_keep_its_photo_in_memory(self):
        worker = Worker()
        thread = threading.Thread(target=worker.run)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(worker.stop)
        gc.collect()
        gc.disable()  # Python's own clean-up may come much later, so it must not be needed
        self.addCleanup(gc.enable)

        def job(photo):
            raise ValueError("no")
        photo = Photo()
        alive = weakref.ref(photo)
        try:
            worker.call(job, photo)
        except ValueError:
            pass
        del photo
        end = time.monotonic() + 2
        while alive() and time.monotonic() < end:
            time.sleep(0.01)
        self.assertIsNone(alive())


if __name__ == "__main__":
    unittest.main()
