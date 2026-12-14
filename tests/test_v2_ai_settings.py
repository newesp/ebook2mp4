"""Shared host, settings retention, connection scope, and usable form geometry."""
import json
import os
from pathlib import Path
from tkinter import ttk
import unittest
from unittest.mock import patch
import test_unified_manuscript as unified
from ebook2mp4.desktop import make_app
from ebook2mp4.gemini import DEFAULT_PROOFREADING_RULES
from ebook2mp4.workflow import ProjectError, ProjectWorkflow
from ebook2mp4.workspace_layout import TOOLBAR_GAP

EVIDENCE = Path(os.environ.get('AI_PROMPT_QA_EVIDENCE', 'docs/verification/v2-ai-prompt-settings'))


class AiSettingsTests(unittest.TestCase):
    setUp = unified.ManuscriptTests.setUp
    app = unified.ManuscriptTests.app

    def _trap_callbacks(self, root):
        errors = []
        root.report_callback_exception = lambda kind, value, tb: errors.append(str(value))
        self.addCleanup(lambda: self.assertEqual(errors, []))

    def test_save_settings_includes_local_connection_and_project_preferences(self):
        root, app = self.app()
        app.gemini_settings()
        app.model.set('gemini-controlled-custom');app.api_key.set('synthetic-key');app.font_size.set('18')
        with patch('ebook2mp4.workflow.ProjectWorkflow.save_gemini_settings') as save:
            app.inner_host.actions.buttons['ai.save-settings'].invoke()
            save.assert_called_once_with('synthetic-key','gemini-controlled-custom')
        self.assertEqual(app.flow.state['manuscript_settings']['font_size'],18)
        self.assertIn('含本機連線',app.inner_host.presentation.summary)
        app.font_size.set('invalid')
        with patch('ebook2mp4.workflow.ProjectWorkflow.save_gemini_settings') as save:
            self.assertFalse(app.save_connection())
            save.assert_not_called()

    def test_shared_host_and_connection_commands_in_both_states(self):
        root, app = self.app()
        app.gemini_settings()
        root.update()
        page = app.ai_settings_page
        self.assertIs(page.master, app.inner_host.content)
        self.assertFalse(app.tool_panel.winfo_ismapped())
        for _ in range(3):
            self.assertEqual(app.inner_host.actions.visible_ids, {'ai.save-settings','ai.test-connection'})
            with patch.object(app, 'test_connection') as callback:
                app.inner_host.actions.buttons['ai.test-connection'].invoke()
                callback.assert_called_once()
            page.toggle_connection()
            root.update()
        app.close_tools()
        self.assertFalse(app.inner_host.actions.callbacks)

    def test_form_fits_and_preserves_inputs_after_failure_and_return(self):
        root, app = self.app()
        app.gemini_settings()
        page = app.ai_settings_page
        app.model.set('gemini-controlled-custom')
        app.api_key.set('synthetic-key')
        for size in ('1360x820','1280x720','900x640'):
            root.state('normal');root.geometry(size)
            for expanded in (False,True):
                if page.expanded != expanded:page.toggle_connection()
                for _ in range(3):root.update();app.layout_workspace()
                self.assertEqual(page.scroll.canvas.yview(), (0,1))
                controls = page.controls
                self.assertEqual(len({w.winfo_height() for w in controls}),1)
                self.assertLessEqual(abs(controls[0].winfo_rooty()-controls[1].winfo_rooty()),2)
        with patch.object(app.flow, '_commit', side_effect=ProjectError('controlled failure')):
            page.save_preferences()
        self.assertEqual(app.model.get(),'gemini-controlled-custom')
        self.assertIn('controlled failure',app.inner_host.presentation.summary)
        app.close_tools();app.gemini_settings();root.update()
        self.assertEqual(app.api_key.get(),'synthetic-key')
        self.assertEqual(app.model.get(),'gemini-controlled-custom')

    def test_prompt_disclosure_edit_save_reset_and_global_persistence(self):
        with patch.dict('os.environ', LOCALAPPDATA=str(self.folder), GEMINI_API_KEY=''):
            root, app = self.app()
            self._trap_callbacks(root)
            app.gemini_settings()
            root.update()
            page = app.ai_settings_page
            self.assertFalse(page.prompt_expanded)
            self.assertFalse(page.prompt_frame.winfo_ismapped())
            # Verify the fixed system protection notice was omitted as requested.
            labels = []
            def collect(w):
                if isinstance(w, ttk.Label):
                    labels.append(str(w.cget('text')))
                for c in w.winfo_children():
                    collect(c)
            collect(page)
            self.assertFalse(any('系統固定保護' in t for t in labels))

            page.prompt_toggle.invoke()
            root.update()
            self.assertTrue(page.prompt_expanded)
            self.assertTrue(page.prompt_frame.winfo_ismapped())
            self.assertEqual(page.prompt_value(), DEFAULT_PROOFREADING_RULES)
            self.assertIn('disabled', str(page.reset_prompt_button.state()))

            custom = '自訂校對規則：保留原文語氣，僅修正錯字。'
            page.prompt_text.delete('1.0', 'end')
            page.prompt_text.insert('1.0', custom)
            root.update()
            self.assertTrue(page.prompt_dirty())
            self.assertIn('尚未儲存', page.prompt_summary.cget('text'))
            self.assertNotIn('disabled', str(page.reset_prompt_button.state()))

            # Empty prompt validation rejects save and preserves editor input.
            page.prompt_text.delete('1.0', 'end')
            page.prompt_text.insert('1.0', '   ')
            root.update()
            app.inner_host.actions.buttons['ai.save-settings'].invoke()
            self.assertIn('校對規則', app.inner_host.presentation.summary)
            self.assertEqual(ProjectWorkflow.gemini_prompt_rules(), DEFAULT_PROOFREADING_RULES)

            page.prompt_text.delete('1.0', 'end')
            page.prompt_text.insert('1.0', custom)
            root.update()
            app.inner_host.actions.buttons['ai.save-settings'].invoke()
            root.update()
            self.assertFalse(page.prompt_dirty())
            self.assertEqual(ProjectWorkflow.gemini_prompt_rules(), custom)
            self.assertIn('含本機連線與提示詞', app.inner_host.presentation.summary)
            self.assertIn('已自訂規則', page.prompt_summary.cget('text'))

            # A second project shares the same global prompt rules.
            other_src = self.folder / 'other.txt'
            other_src.write_bytes('第二本書。'.encode('utf-8'))
            other_flow = ProjectWorkflow.create(self.folder / 'book2', '第二本書')
            other_batch = other_flow.import_txt(other_flow.inspect_txt(other_src))
            root2, app2 = make_app()
            self.addCleanup(lambda: app2.close() if root2.winfo_exists() else None)
            app2.flow, app2.batch_id = other_flow, other_batch
            app2.refresh()
            app2.gemini_settings()
            root2.update()
            self.assertEqual(app2.ai_settings_page.prompt_value(), custom)
            self.assertIn('已自訂規則', app2.ai_settings_page.prompt_summary.cget('text'))

            # Reset to default fills default rules, marks dirty until saved.
            page.reset_prompt_button.invoke()
            root.update()
            self.assertEqual(page.prompt_value(), DEFAULT_PROOFREADING_RULES)
            self.assertTrue(page.prompt_dirty())
            self.assertIn('disabled', str(page.reset_prompt_button.state()))
            app.inner_host.actions.buttons['ai.save-settings'].invoke()
            root.update()
            self.assertFalse(page.prompt_dirty())
            self.assertEqual(ProjectWorkflow.gemini_prompt_rules(), DEFAULT_PROOFREADING_RULES)

    def test_unsaved_prompt_leave_confirmation_and_discard_restore(self):
        with patch.dict('os.environ', LOCALAPPDATA=str(self.folder), GEMINI_API_KEY=''):
            root, app = self.app()
            self._trap_callbacks(root)
            app.gemini_settings()
            page = app.ai_settings_page
            page.prompt_toggle.invoke()
            root.update()

            page.prompt_text.delete('1.0', 'end')
            page.prompt_text.insert('1.0', '未儲存的臨時規則')
            root.update()
            self.assertTrue(page.prompt_dirty())

            with patch('ebook2mp4.manuscript_settings.messagebox.askyesno', return_value=False) as ask:
                app.inner_host.back.invoke()
                ask.assert_called_once()
            self.assertTrue(app.tools_open)
            self.assertEqual(page.prompt_value(), '未儲存的臨時規則')

            with patch('ebook2mp4.manuscript_settings.messagebox.askyesno', return_value=True) as ask:
                app.open_tools(0)
                ask.assert_called_once()
            self.assertEqual(app.active_tool, 0)
            app.gemini_settings()
            root.update()
            self.assertFalse(page.prompt_dirty())
            self.assertEqual(page.prompt_value(), DEFAULT_PROOFREADING_RULES)

            page.prompt_text.delete('1.0', 'end')
            page.prompt_text.insert('1.0', '又修改一次')
            root.update()
            with patch('ebook2mp4.manuscript_settings.messagebox.askyesno', return_value=True) as ask:
                app.inner_host.back.invoke()
                ask.assert_called_once()
            self.assertFalse(app.tools_open)
            self.assertEqual(page.prompt_value(), DEFAULT_PROOFREADING_RULES)

    def test_prompt_native_layout_alignment_and_scroll_qa(self):
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        with patch.dict('os.environ', LOCALAPPDATA=str(self.folder), GEMINI_API_KEY=''):
            root, app = self.app()
            self._trap_callbacks(root)
            app.gemini_settings()
            page = app.ai_settings_page
            root.state('zoomed')
            root.update()
            app.layout_workspace()
            root.update()
            from PIL import ImageGrab
            page.prompt_toggle.invoke()
            for _ in range(3):
                root.update()
                app.layout_workspace()
            ImageGrab.grab(window=root.winfo_id()).save(EVIDENCE / 'native-maximized.png')

            rows = []
            scroll_regions = []
            outer_bar = next(w for w in page.scroll.winfo_children() if isinstance(w, ttk.Scrollbar))
            long_rules = '\n'.join(f'第 {i+1} 條自訂校對規則：保留原文句讀與專有名詞，不隨意增刪文字。' for i in range(18))
            short_rules = '只修明顯錯字，不改標點。'

            def record_scroll(size, state):
                root.update()
                page.scroll.update_idletasks()
                vh = float(page.scroll.canvas.winfo_height())
                ch = float(page.scroll.content.winfo_reqheight())
                lo, hi = page.scroll.canvas.yview()
                visible = bool(outer_bar.winfo_ismapped())
                max_off = max(0.0, ch - vh)
                row = dict(
                    page='ai-settings', size=size, state=state, owner='ai-settings-scroll-page',
                    measurement_source='tests/test_v2_ai_settings.py',
                    viewport_height=round(vh, 1), content_height=round(ch, 1),
                    scrollbar_visible=visible, max_offset=round(max_off, 1),
                )
                if visible:
                    row['thumb_fraction'] = round(min(1.0, vh / max(1.0, ch)), 4)
                scroll_regions.append(row)

            # 1360x820 collapsed (short/fit), prompt-short, prompt-default, both-expanded-long
            for size in ('1360x820', '1280x720', '900x640'):
                root.state('normal')
                root.geometry(size)
                if page.expanded:
                    page.toggle_connection()
                if page.prompt_expanded:
                    page.toggle_prompt()
                for _ in range(3):
                    root.update()
                    app.layout_workspace()
                # Peer disclosure buttons must match width/height and left edge
                self.assertLessEqual(abs(page.toggle.winfo_width() - page.prompt_toggle.winfo_width()), 2)
                self.assertLessEqual(abs(page.toggle.winfo_height() - page.prompt_toggle.winfo_height()), 2)
                self.assertLessEqual(abs(page.toggle.winfo_rootx() - page.prompt_toggle.winfo_rootx()), 2)
                # Footer horizontal gap & bounds
                b_test = app.inner_host.actions.buttons['ai.test-connection']
                b_save = app.inner_host.actions.buttons['ai.save-settings']
                hgap = b_save.winfo_rootx() - b_test.winfo_rootx() - b_test.winfo_width()
                self.assertEqual(hgap, TOOLBAR_GAP)
                self.assertLessEqual(b_save.winfo_rootx() + b_save.winfo_width(), root.winfo_rootx() + root.winfo_width() - 8)
                self.assertEqual(page.scroll.canvas.yview(), (0.0, 1.0))
                self.assertFalse(outer_bar.winfo_ismapped())
                record_scroll(size, 'collapsed')

                page.toggle_prompt()
                page._set_prompt_text(DEFAULT_PROOFREADING_RULES)
                for _ in range(3):
                    root.update()
                    app.layout_workspace()
                header_bottom = page.reset_prompt_button.winfo_rooty() + page.reset_prompt_button.winfo_height()
                vgap = page.prompt_text.winfo_rooty() - header_bottom
                self.assertEqual(vgap, 2 * TOOLBAR_GAP)
                if size == '1360x820':
                    ImageGrab.grab(window=root.winfo_id()).save(EVIDENCE / 'native-1360x820-prompt-expanded.png')
                if size == '900x640':
                    ImageGrab.grab(window=root.winfo_id()).save(EVIDENCE / 'native-900x640-prompt-expanded.png')
                    # Scroll outer page to end and verify fixed footer stays pinned
                    footer_y_before = b_save.winfo_rooty()
                    page.scroll.canvas.yview_moveto(1.0)
                    root.update()
                    self.assertEqual(page.scroll.canvas.yview()[1], 1.0)
                    self.assertEqual(b_save.winfo_rooty(), footer_y_before)
                    page.scroll.canvas.yview_moveto(0.0)
                record_scroll(size, 'prompt-expanded-default')
                rows.append(dict(
                    size=size,
                    disclosure_sizes=[(page.toggle.winfo_width(), page.toggle.winfo_height()),
                                      (page.prompt_toggle.winfo_width(), page.prompt_toggle.winfo_height())],
                    footer_gap=hgap, prompt_header_gap=vgap,
                ))

            # Short & long prompt editor scroll checks at 1360x820
            root.state('normal')
            root.geometry('1360x820')
            page._set_prompt_text(short_rules)
            for _ in range(3):
                root.update()
                app.layout_workspace()
            self.assertEqual(page.prompt_text.yview(), (0.0, 1.0))
            self.assertFalse(page.prompt_scroll.winfo_ismapped())
            record_scroll('1360x820', 'prompt-expanded-short')

            page.toggle_connection()
            page._set_prompt_text(long_rules)
            for _ in range(3):
                root.update()
                app.layout_workspace()
            self.assertLess(page.prompt_text.yview()[1], 1.0)
            self.assertTrue(page.prompt_scroll.winfo_ismapped())
            page.prompt_text.yview_moveto(1.0)
            root.update()
            self.assertEqual(page.prompt_text.yview()[1], 1.0)
            self.assertTrue(outer_bar.winfo_ismapped())
            page.scroll.canvas.yview_moveto(1.0)
            root.update()
            self.assertEqual(page.scroll.canvas.yview()[1], 1.0)
            record_scroll('1360x820', 'both-expanded-long')

            # Files-collapsed at 900x640
            root.geometry('900x640')
            app.toggle_focus()
            for _ in range(3):
                root.update()
                app.layout_workspace()
            record_scroll('900x640', 'both-expanded-long-files-collapsed')
            app.toggle_focus()

            (EVIDENCE / 'native-layout-regression.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
            (EVIDENCE / 'scroll-contract.json').write_text(
                json.dumps(dict(coverage_complete=True, regions=scroll_regions), ensure_ascii=False, indent=2),
                encoding='utf-8')
            page.reset_unsaved_prompt()
