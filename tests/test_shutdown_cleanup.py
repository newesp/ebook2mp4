"""Regression tests for deterministic app shutdown and resource release."""
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from ebook2mp4.desktop import make_app
from ebook2mp4.movie_playback import MoviePlayback
from ebook2mp4.workflow import ProjectError


class ShutdownCleanupTests(unittest.TestCase):
    def test_workbench_close_destroys_root_even_if_kokoro_shutdown_raises(self):
        root, app = make_app(restore_last_project=False)
        try:
            with patch('ebook2mp4.kokoro_runtime.shutdown', side_effect=ProjectError('temp busy')):
                app.close()
            try:
                exists = bool(root.winfo_exists())
            except tk.TclError:
                exists = False
            self.assertFalse(exists)
        finally:
            try:
                if root.winfo_exists():
                    root.destroy()
            except tk.TclError:
                pass

    def test_movie_playback_stop_cancels_jobs_even_if_mci_stop_fails(self):
        root = tk.Tk()
        try:
            player = MoviePlayback(root, flow=None, on_close=lambda: None)
            prepare = MagicMock()
            frame = MagicMock()
            player.prepare_job = prepare
            player.frame_job = frame
            with patch.object(player.player, 'stop', side_effect=ProjectError('mci error')):
                player.stop()
            prepare.cancel.assert_called_once()
            frame.cancel.assert_called_once()
        finally:
            if root.winfo_exists():
                root.destroy()

    def test_output_versions_close_returns_pending_not_cancelled_when_job_running(self):
        from ebook2mp4.output_versions_desktop import OutputVersionsPage
        page = OutputVersionsPage.__new__(OutputVersionsPage)
        page.closing = False
        page.stop = MagicMock()
        page.check_job = MagicMock()
        page.schedule = MagicMock()
        page.movie_player = None
        page.timer = None
        page.destroy = MagicMock()
        result = page.close()
        self.assertIsNot(result, False)
        page.check_job.cancel.assert_called_once()
        page.schedule.assert_called_once()


if __name__ == '__main__':
    unittest.main()
