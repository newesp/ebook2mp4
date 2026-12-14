"""Release preview resources after a continuous interval off screen."""
import tempfile

from PIL import Image


HIDDEN_MS = 10 * 60 * 1000


class HiddenPreview:
    def __init__(self, widgets, release, restore):
        self.widgets = widgets
        self.owner = widgets[0]
        self.top = self.owner.winfo_toplevel()
        self.release = release
        self.restore = restore
        self.timer = self.pending = None
        self.expired = self.closed = False
        self.bindings = []
        for widget in (*widgets, self.top):
            for event in ('<Map>', '<Unmap>'):
                token = widget.bind(event, self.changed, add='+')
                self.bindings.append((widget, event, token))
        self.owner.bind('<Destroy>', self.destroy, add='+')
        self.updated()

    def visible(self):
        return self.top.state() not in ('iconic', 'withdrawn') and any(
            widget.winfo_viewable() for widget in self.widgets)

    def changed(self, event):
        if event.widget is self.top or event.widget in self.widgets:
            self.updated()

    def updated(self):
        # Settle Tk's map/unmap cascade before inspecting the final geometry.
        if not self.closed and self.pending is None:
            self.pending = self.owner.after_idle(self.sync)

    def sync(self):
        self.pending = None
        if self.visible():
            if self.timer is not None:
                self.owner.after_cancel(self.timer)
                self.timer = None
            if self.expired:
                self.expired = False
                self.restore()
        elif self.timer is None:
            if not self.expired:
                self.timer = self.owner.after(HIDDEN_MS, self.expire)
            elif not self.try_release():
                # A producer still owns the resource. Recheck without stopping it.
                self.timer = self.owner.after(1000, self.expire)

    def try_release(self):
        try:
            return self.release()
        except OSError:
            # Parking is optional. Retain the live frame if temp storage is full.
            return True

    def expire(self):
        self.timer = None
        if not self.visible():
            self.expired = True
            self.updated()

    def destroy(self, event):
        if event.widget is self.owner:
            self.closed = True
            for timer in (self.pending, self.timer):
                if timer is not None:
                    self.owner.after_cancel(timer)
            for widget, sequence, token in self.bindings:
                if widget.winfo_exists():
                    widget.unbind(sequence, token)


class PreviewStill:
    """Keep the exact displayed frame (including a scrubbed frame) across eviction."""
    def __init__(self, owner):
        self.image = self.backing = None
        owner.bind('<Destroy>', lambda e: self.replace(None) if e.widget is owner else None, add='+')

    def replace(self, image):
        if self.backing is not None:
            self.backing.close()
            self.backing = None
        self.image = image

    def release(self):
        if self.image is not None:
            stream = tempfile.TemporaryFile()
            try:
                self.image.save(stream, format='PNG', compress_level=1)
                stream.seek(0)
            except BaseException:
                stream.close()
                raise
            self.backing = stream
            self.image = None

    def restore(self):
        if self.backing is not None:
            self.backing.seek(0)
            with Image.open(self.backing) as image:
                self.replace(image.copy())
