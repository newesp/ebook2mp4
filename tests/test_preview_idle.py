"""Native visibility, working previews and unsaved inputs at idle expiry."""
import time
import unittest
from unittest.mock import patch

from PIL import Image

import test_unified_manuscript as fixture
from test_pdf import pdf_bytes
from ebook2mp4.preview_idle import HIDDEN_MS


class PreviewIdle(unittest.TestCase):
    setUp = fixture.ManuscriptTests.setUp
    app = fixture.ManuscriptTests.app
    spin = fixture.ManuscriptTests.spin

    def test_pdf_minimize_restore_preserves_edits_page_and_view(self):
        self.assertEqual(HIDDEN_MS, 600_000)
        root, app = self.app()
        path = self.folder/'scan.pdf'
        path.write_bytes(pdf_bytes(3))
        job = app.flow.start_pdf_extraction(app.flow.inspect_pdf(path), 1, 3)
        self.assertTrue(job.wait(5))
        app.batch_id = app.flow.finish_pdf_extraction(job)
        app.refresh()
        app.page_number.set('2')
        app.source_zoom.set('150%')
        app.render_source_page()
        self.spin(root, lambda: app.source_image is not None and app.source_tools.image_future is None)
        canvas = app.image_canvas
        editor = app.source_tools.region_text
        editor.insert('end', '人工區域文字')
        app.editor.insert('end', '手動校對')
        canvas.yview_moveto(.28)
        root.update()
        position = canvas.yview()[0]
        pixels = app.source_image.tobytes()
        original = app.source_image
        cache = app.source_tools.idle_preview
        with patch('ebook2mp4.preview_idle.HIDDEN_MS', 300):
            root.iconify()
            self.spin(root, lambda: cache.timer is not None)
            root.deiconify()
            self.spin(root, lambda: cache.timer is None)
            self.assertIs(app.source_image, original)
            time.sleep(.35)
            root.update()
            self.assertIs(app.source_image, original)
            root.iconify()
            self.spin(root, lambda: app.source_image is None)
            self.assertIsNone(app.flow._pdf_preview_cache)
            self.assertIsNone(canvas.page_image)
            root.deiconify()
            self.spin(root, lambda: app.source_image is not None)
        self.assertEqual(pixels, app.source_image.tobytes())
        self.assertEqual(app.page_number.get(), '2')
        self.assertEqual(app.source_zoom.get(), '150%')
        self.assertTrue(editor.get('1.0', 'end-1c').endswith('人工區域文字'))
        self.assertTrue(app.current_text.endswith('手動校對'))
        self.assertAlmostEqual(canvas.yview()[0], position, delta=.01)

    def test_hidden_video_tab_keeps_pending_image_and_waits_for_work(self):
        root, app = self.app()
        app.batch_video()
        page = app.production.current
        self.spin(root, lambda: page.check_job is None)
        path = self.folder/'pending.png'
        Image.new('RGB', (192, 108), 'orange').save(path)
        with patch('tkinter.filedialog.askopenfilename', return_value=str(path)):
            page.choose_button.invoke()
        self.spin(root, lambda: page.check_job is None)
        pending = page.pending_image
        self.assertIsNotNone(pending)
        pixels = page.preview_image.tobytes()
        cache = page.idle_preview
        with patch('ebook2mp4.preview_idle.HIDDEN_MS', 80):
            page.notebook.select(2)
            # The owner still has a producer, even with the canvas off screen.
            with patch.object(page, 'preview_playing', True):
                self.spin(root, lambda: cache.expired)
                self.assertIsNotNone(page.preview_image)
            self.spin(root, lambda: page.preview_image is None)
            self.assertIsNone(page.photo)
            self.assertIs(page.pending_image, pending)
            self.assertTrue(page.dirty)
            handle = page.still.backing
            page.notebook.select(0)
            self.spin(root, lambda: page.preview_image is not None)
        self.assertTrue(handle.closed)
        self.assertEqual(pixels, page.preview_image.tobytes())
        self.assertTrue(page.dirty)
