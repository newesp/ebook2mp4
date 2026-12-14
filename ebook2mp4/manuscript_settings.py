"""AI preferences content for the shared manuscript inner-page host."""
import math
import tkinter as tk
from tkinter import font as tkfont, messagebox, ttk
from .desktop_shell import ActionSpec, PagePresentation
from .ui_controls import AutoHideScrollbar
from .workflow import ProjectWorkflow, ProjectError
from .workspace_layout import TOOLBAR_GAP


class AiSettingsPage(ttk.Frame):
    page_id = 'manuscript.ai-settings'

    def __init__(self, app, host):
        super().__init__(host.content, padding=(20, 6))
        self.app, self.host = app, host
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        from .production_desktop import ScrollPage
        self.scroll = app.settings_scroll = ScrollPage(self)
        self.scroll.grid(row=0, column=0, sticky='nsew')
        bar = next(w for w in self.scroll.winfo_children() if isinstance(w, ttk.Scrollbar))
        def view(first, last):
            bar.set(first, last)
            bar.grid_remove() if float(first) <= 0 and float(last) >= 1 else bar.grid()
        self.scroll.canvas.configure(yscrollcommand=view)
        self.content = content = self.scroll.content
        content.columnconfigure((0, 1), weight=1, uniform='ai-field')
        app.settings_status = ttk.Label(self, text='偏好設定變更即保存；API Key 與校對提示詞按「儲存設定」寫入本機')
        app.font_size = tk.StringVar(value='12')
        app.script = tk.StringVar(value='自動')
        app.normalize_punctuation = tk.BooleanVar(value=True)
        app.model = tk.StringVar(value='gemini-2.5-flash')
        app.api_key = tk.StringVar()
        try:
            connection = ProjectWorkflow.gemini_settings()
            app.model.set(connection['model'])
            app.api_key.set(connection['key'])
        except ProjectError:
            pass
        from .gemini import DEFAULT_PROOFREADING_RULES
        self.default_prompt_rules = DEFAULT_PROOFREADING_RULES
        try:
            self.saved_prompt_rules = ProjectWorkflow.gemini_prompt_rules()
        except ProjectError:
            self.saved_prompt_rules = DEFAULT_PROOFREADING_RULES
        self._setting_prompt = False

        self.controls = []
        self.service = tk.StringVar(value='Gemini')
        for i, (label, variable, values) in enumerate((
                ('AI 校對服務', self.service, ('Gemini',)),
                ('模型（可手動輸入）', app.model, ('gemini-3.8-flash','gemini-2.5-flash','gemini-2.5-pro')),
                ('校對文字', app.script, ('自動','繁體','簡體','保留原樣')),
                ('編輯器字級', app.font_size, ('10','12','14','16','18','20','24')))):
            field = ttk.Frame(content)
            field.grid(row=i//2, column=i%2, sticky='ew', padx=(0,12), pady=(0,8))
            field.columnconfigure(0, weight=1)
            ttk.Label(field, text=label).grid(row=0, column=0, sticky='w', pady=(0,4))
            combo = ttk.Combobox(field, textvariable=variable, values=values, width=12,
                state='normal' if variable is app.model else 'readonly', style='Workspace.TCombobox')
            combo.grid(row=1, column=0, sticky='ew')
            for event in ('<<ComboboxSelected>>','<FocusOut>','<Return>'):
                combo.bind(event, self.save_preferences)
            self.controls.append(combo)

        ttk.Checkbutton(content, text='統一中文全形標點', variable=app.normalize_punctuation,
            command=self.save_preferences).grid(row=2, column=0, columnspan=2, sticky='w', pady=(0, 4))

        btn_font = tkfont.Font(font=ttk.Style(self).lookup('Workspace.TButton', 'font') or ('Microsoft JhengHei', 10))
        disclosure_labels = ('服務連線設定（展開）', '服務連線設定（收合）', '校對提示詞（展開）', '校對提示詞（收合）')
        disclosure_width = math.ceil(max(btn_font.measure(lbl) for lbl in disclosure_labels) / max(1, btn_font.measure('0'))) + 2

        conn_row = ttk.Frame(content)
        conn_row.grid(row=3, column=0, columnspan=2, sticky='ew', padx=(0, 12), pady=(0, 4))
        conn_row.columnconfigure(1, weight=1)
        self.toggle = ttk.Button(conn_row, text='服務連線設定（展開）', width=disclosure_width,
                                 command=self.toggle_connection, style='Workspace.TButton')
        self.toggle.grid(row=0, column=0, sticky='w')
        self.connection_summary = ttk.Label(conn_row, text='本機加密保存 API Key（不放入書籍專案）', foreground='#58695f')
        self.connection_summary.grid(row=0, column=1, sticky='w', padx=(12, 0))

        app.connection_frame = self.connection = ttk.Frame(content)
        self.connection.columnconfigure(0, weight=1)
        ttk.Label(self.connection, text='Gemini API Key（僅儲存在本機）').grid(row=0, column=0, sticky='w', pady=(0,4))
        self.key_entry = ttk.Entry(self.connection, textvariable=app.api_key, show='●', style='Workspace.TEntry')
        self.key_entry.grid(row=1, column=0, sticky='ew')
        self.expanded = False

        prompt_row = ttk.Frame(content)
        prompt_row.grid(row=5, column=0, columnspan=2, sticky='ew', padx=(0, 12), pady=(0, 4))
        prompt_row.columnconfigure(1, weight=1)
        self.prompt_toggle = ttk.Button(prompt_row, text='校對提示詞（展開）', width=disclosure_width,
                                        command=self.toggle_prompt, style='Workspace.TButton')
        self.prompt_toggle.grid(row=0, column=0, sticky='w')
        self.prompt_summary = ttk.Label(prompt_row, text='', foreground='#58695f')
        self.prompt_summary.grid(row=0, column=1, sticky='w', padx=(12, 0))

        self.prompt_frame = ttk.Frame(content)
        self.prompt_frame.columnconfigure(0, weight=1)
        prompt_header = ttk.Frame(self.prompt_frame)
        prompt_header.grid(row=0, column=0, sticky='ew')
        prompt_header.columnconfigure(0, weight=1)
        ttk.Label(prompt_header, text='校對規則內容（可修改，影響各書 AI 校對）').grid(row=0, column=0, sticky='w')
        self.reset_prompt_button = ttk.Button(prompt_header, text='恢復預設提示詞',
                                              command=self.reset_prompt_to_default, style='Workspace.TButton')
        self.reset_prompt_button.grid(row=0, column=1, sticky='e')

        prompt_box = ttk.Frame(self.prompt_frame)
        prompt_box.grid(row=1, column=0, sticky='ew', pady=(2 * TOOLBAR_GAP, 0))
        prompt_box.columnconfigure(0, weight=1)
        self.prompt_text = tk.Text(
            prompt_box, wrap='word', undo=True, autoseparators=True, height=7, width=1,
            font=('Microsoft JhengHei', 10), bg='#ffffff', fg='#263d34',
            insertbackground='#315d43', selectbackground='#c5ddc8',
            relief='flat', padx=10, pady=8, spacing1=2, spacing3=4,
            highlightthickness=1, highlightbackground='#dfe5dd', highlightcolor='#315d43')
        self.prompt_text.grid(row=0, column=0, sticky='ew')
        self.prompt_scroll = AutoHideScrollbar(prompt_box, command=self.prompt_text.yview)
        self.prompt_scroll.grid(row=0, column=1, sticky='ns')
        self.prompt_text.configure(yscrollcommand=self.prompt_scroll.set)
        self._set_prompt_text(self.saved_prompt_rules)
        self.prompt_text.bind('<<Modified>>', self._on_prompt_modified)
        self.prompt_expanded = False

        self.scroll.bind_scroll()
        self.prompt_text.bind('<MouseWheel>', self._on_prompt_wheel)
        self.sync_prompt_state()

    def _on_prompt_wheel(self, event):
        if event.delta:
            units = -int(event.delta / 120) if abs(event.delta) >= 120 else (-1 if event.delta > 0 else 1)
            if self.prompt_text.yview() != (0.0, 1.0):
                self.prompt_text.yview_scroll(units, 'units')
            else:
                self.scroll.canvas.yview_scroll(units, 'units')
        return 'break'

    def _set_prompt_text(self, value: str):
        self._setting_prompt = True
        try:
            state = str(self.prompt_text.cget('state'))
            if state == 'disabled':
                self.prompt_text.configure(state='normal')
            self.prompt_text.delete('1.0', 'end')
            self.prompt_text.insert('1.0', value)
            self.prompt_text.edit_reset()
            self.prompt_text.edit_modified(False)
            if state == 'disabled':
                self.prompt_text.configure(state='disabled')
        finally:
            self._setting_prompt = False

    def prompt_value(self) -> str:
        return self.prompt_text.get('1.0', 'end-1c').replace('\r\n', '\n').replace('\r', '\n').strip()

    def prompt_dirty(self) -> bool:
        return self.prompt_value() != self.saved_prompt_rules.strip()

    def _on_prompt_modified(self, _event=None):
        if not self.prompt_text.edit_modified():
            return
        self.prompt_text.edit_modified(False)
        if self._setting_prompt:
            return
        self.sync_prompt_state()
        if self.prompt_dirty():
            self.app.settings_status.configure(text='提示詞已修改（尚未儲存）；按「儲存設定」套用至本機全域設定')
        else:
            self.app.settings_status.configure(text='偏好設定變更即保存；API Key 與校對提示詞按「儲存設定」寫入本機')
        self.host.refresh(self.page_id)

    def sync_prompt_state(self):
        current = self.prompt_value()
        dirty = self.prompt_dirty()
        if dirty:
            badge = '已修改（尚未儲存） · 本機全域設定，適用所有書籍'
            color = '#263d34'
        elif current == self.default_prompt_rules:
            badge = '使用預設規則 · 本機全域設定，適用所有書籍'
            color = '#58695f'
        else:
            badge = '已自訂規則 · 本機全域設定，適用所有書籍'
            color = '#58695f'
        self.prompt_summary.configure(text=badge, foreground=color)
        busy = bool(self.app.workspace_busy)
        self.reset_prompt_button.configure(
            state='disabled' if busy or current == self.default_prompt_rules else 'normal')

    def reload_saved_prompt(self):
        if self.prompt_dirty():
            return
        try:
            self.saved_prompt_rules = ProjectWorkflow.gemini_prompt_rules()
        except ProjectError:
            self.saved_prompt_rules = self.default_prompt_rules
        self._set_prompt_text(self.saved_prompt_rules)
        self.sync_prompt_state()

    def mark_prompt_saved(self, rules: str):
        self.saved_prompt_rules = rules
        if self.prompt_value() != rules:
            self._set_prompt_text(rules)
        self.sync_prompt_state()

    def reset_unsaved_prompt(self):
        self._set_prompt_text(self.saved_prompt_rules)
        self.sync_prompt_state()
        self.app.settings_status.configure(text='已還原為上次儲存的校對提示詞')
        self.host.refresh(self.page_id)

    def reset_prompt_to_default(self):
        if self.app.workspace_busy:
            return
        self._set_prompt_text(self.default_prompt_rules)
        self.sync_prompt_state()
        if self.prompt_dirty():
            self.app.settings_status.configure(text='已恢復預設提示詞（尚未儲存）；按「儲存設定」寫入本機')
        else:
            self.app.settings_status.configure(text='已恢復為預設校對提示詞')
        self.host.refresh(self.page_id)

    def confirm_discard_prompt(self) -> bool:
        if not self.prompt_dirty():
            return True
        if messagebox.askyesno(
                '提示詞尚未儲存',
                '校對提示詞有未儲存的修改。\n要直接捨棄修改並還原為已儲存版本嗎？',
                parent=self.app.root, default='no'):
            self.reset_unsaved_prompt()
            return True
        return False

    def save_preferences(self, event=None):
        self.app.save_manuscript_settings(event)
        self.host.refresh(self.page_id)

    def toggle_connection(self):
        self.expanded = not self.expanded
        if self.expanded:
            self.connection.grid(row=4, column=0, columnspan=2, sticky='ew', padx=(0,12), pady=(0,6))
        else:
            self.connection.grid_remove()
        self.toggle.configure(text='服務連線設定（收合）' if self.expanded else '服務連線設定（展開）')

    def toggle_prompt(self):
        self.prompt_expanded = not self.prompt_expanded
        if self.prompt_expanded:
            self.prompt_frame.grid(row=6, column=0, columnspan=2, sticky='ew', padx=(0,12), pady=(0,10))
            self.scroll.reveal(self.prompt_frame)
        else:
            self.prompt_frame.grid_remove()
        self.prompt_toggle.configure(text='校對提示詞（收合）' if self.prompt_expanded else '校對提示詞（展開）')

    def command(self, callback):
        callback()
        self.host.refresh(self.page_id)

    def describe(self):
        app = self.app
        busy = bool(app.workspace_busy)
        for i, control in enumerate(self.controls):
            control.configure(state='disabled' if busy else 'normal' if i == 1 else 'readonly')
        self.key_entry.configure(state='disabled' if busy else 'normal')
        self.toggle.configure(state='disabled' if busy else 'normal')
        self.prompt_toggle.configure(state='disabled' if busy else 'normal')
        self.prompt_text.configure(state='disabled' if busy else 'normal')
        self.sync_prompt_state()
        batch = app.flow._batch(app.batch_id) if app.flow and app.batch_id else None
        return PagePresentation(1, 'AI 設定', app.settings_status.cget('text'), (
            ActionSpec('ai.back', '← 返回文稿', 'back', app.close_tools),
            ActionSpec('ai.test-connection', '測試連線', 'secondary', lambda:self.command(app.test_connection)),
            ActionSpec('ai.save-settings', '儲存設定', 'primary', lambda:self.command(app.save_connection))),
            busy=busy), '目前文件 · '+batch['name'] if batch else 'AI 校對設定'
