import contextlib
import io
import unittest
from unittest import mock

import app
from yeek import engine, server, worker


class Startup(unittest.TestCase):
    def start(self, prepare=None, busy=False, running=(False,)):
        """Run app.main() with the slow and visible parts replaced. Returns (worker, printed text)."""
        with mock.patch.object(engine, "Engine") as fake, \
                mock.patch.object(worker, "Worker") as jobs, \
                mock.patch.object(server, "make_server", side_effect=OSError if busy else None), \
                mock.patch.object(app, "already_running", side_effect=running), \
                mock.patch.object(app.webbrowser, "open") as self.opened, \
                mock.patch.object(app.sys, "argv", ["app.py"]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            fake.return_value.prepare.side_effect = prepare
            app.main()
            return jobs.return_value, out.getvalue()

    def test_a_model_that_cannot_load_does_not_stop_the_program(self):
        jobs, text = self.start(prepare=RuntimeError("no memory"))
        jobs.run.assert_called_once()
        self.assertIn("no memory", text)

    def test_opening_it_twice_quickly(self):
        jobs, text = self.start(busy=True, running=(False, True))
        self.assertIn("already open", text)
        self.opened.assert_called_once()
        jobs.run.assert_not_called()

    def test_port_used_by_another_program(self):
        with self.assertRaisesRegex(SystemExit, "Another program"):
            self.start(busy=True, running=(False, False))


if __name__ == "__main__":
    unittest.main()
