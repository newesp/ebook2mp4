"""Local PDFium adapter. Native calls are serialized; page handles are scoped to one operation."""
from __future__ import annotations

import shutil
import tempfile
import weakref
import os
from io import BytesIO
from pathlib import Path
import threading
import unicodedata
import math
from copy import deepcopy
from contextlib import closing, nullcontext

from .workflow import ProjectError, file_digest


_native_lock = threading.RLock()


def source_stamp(path: Path):
    """Identify replacements and in-place edits, including restored write times."""
    with path.open('rb') as stream:
        stat = os.fstat(stream.fileno())
        changed = stat.st_ctime_ns
        if os.name == 'nt':
            import ctypes
            import msvcrt
            # FILE_BASIC_INFO has four LARGE_INTEGER times and a padded DWORD.
            # Windows stat.ctime is creation time. Query the NT change time.
            info = (ctypes.c_int64 * 5)()
            handle = ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
            if not ctypes.windll.kernel32.GetFileInformationByHandleEx(
                    handle, 0, ctypes.byref(info), ctypes.sizeof(info)) or not info[3]:
                return None
            changed = info[3]
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, changed


def engine():
    try:
        import pypdfium2  # type: ignore[import-untyped]
        return pypdfium2
    except ImportError:
        raise ProjectError('缺少 PDF 元件，請重新安裝完整程式；仍可使用 TXT。') from None


def open_document(data):
    pdfium = engine()
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as error:
        reason = '文件受密碼保護，不提供解密' if error.err_code == 4 else 'PDF 損毀或格式無法讀取'
        raise ProjectError(reason + '。請更換 PDF 來源。') from None
    return document


def _release_document(doc, stream):
    with _native_lock:
        try:
            doc.close()
        finally:
            stream.close()


class PdfPreview:
    """A disk-backed snapshot shared by page previews and extraction jobs."""

    def __init__(self, path: Path, *, original_name: str | None = None):
        self.path = Path(original_name) if original_name else path
        stream = tempfile.TemporaryFile()
        try:
            self.sha256, self.size = file_digest(path, stream)
            stream.seek(0)
            with _native_lock:
                doc = open_document(stream)
                self._release = weakref.finalize(self, _release_document, doc, stream)
                self.page_count = len(doc)
                if not self.page_count:
                    raise ProjectError('PDF 沒有頁面，請更換來源。')
            self.document = doc
            self._stream = stream
        except BaseException:
            if hasattr(self, '_release'):
                self._release()
            else:
                stream.close()
            raise

    def copy_to(self, output):
        with _native_lock:
            self._stream.seek(0)
            shutil.copyfileobj(self._stream, output, length=1024 * 1024)

    @property
    def data(self) -> bytes:
        """Materialize an explicit bytes request from an external caller."""
        with _native_lock:
            self._stream.seek(0)
            return self._stream.read()


def inspect(filename: str | Path) -> PdfPreview:
    path = Path(filename).resolve()
    if path.suffix.lower() != '.pdf':
        raise ProjectError('請選擇 PDF 來源。')
    try:
        return PdfPreview(path)
    except OSError:
        raise ProjectError('PDF 不可讀或暫存空間不足，請檢查來源與可用空間。') from None


def validate_range(start, end, count):
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= count:
        raise ProjectError(f'頁碼必須為整數，且 1 ≤ 起始頁 ≤ 結束頁 ≤ {count}。')


def render(data: bytes | PdfPreview, number: int, count: int, *, ocr: bool = False, rotation: int = 0) -> bytes:
    validate_range(number, number, count)
    if type(rotation) is not int or rotation not in (0, 90, 180, 270):
        raise ProjectError('旋轉角度必須為 0、90、180 或 270 度。')
    with _native_lock, (
        nullcontext(data.document) if isinstance(data, PdfPreview) else closing(open_document(data))
    ) as doc, closing(doc[number - 1]) as page:
        width, height = page.get_size()
        # Bound dimensions and memory even for unusually large page boxes.
        scale = (min(300 / 72, (25_000_000 / max(width * height, 1)) ** .5) if ocr else
                 min(900 / max(width, 1), 1100 / max(height, 1), 2))
        try:
            with closing(page.render(scale=scale, rotation=rotation)) as bitmap:
                with bitmap.to_pil() as image, BytesIO() as output:
                    image.save(output, format='PNG')
                    return output.getvalue()
        except Exception:
            raise ProjectError('此頁無法產生預覽，請更換來源或檢查 PDF。') from None


class PdfExtraction:
    """A cancellable candidate; only the workflow publishes it as a new batch."""
    def __init__(self, preview: PdfPreview, start: int, end: int, *, mode='text-layer', language='繁中＋英文',
                 numbers=None, rotation=0, base_pages=None, base_issues=None, source_batch=None,
                 layout='block', region=None, text_range=None, publication_baseline=None,
                 candidate_numbers=None, source_fingerprint=None, preserve_on_failure=False):
        validate_range(start, end, preview.page_count)
        if mode not in ('text-layer', 'ocr', 'auto'):
            raise ProjectError('請選擇自動、文字層或全部強制 OCR。')
        if type(rotation) is not int or rotation not in (0, 90, 180, 270):
            raise ProjectError('旋轉角度必須為 0、90、180 或 270 度。')
        from .ocr import LANGUAGES
        if language not in LANGUAGES:
            raise ProjectError('請選擇有效的 OCR 語言。')
        self.mode, self.language = mode, language
        self.numbers = tuple(range(start, end + 1) if numbers is None else numbers)
        if (not self.numbers or any(type(n) is not int or not start <= n <= end for n in self.numbers)
                or tuple(sorted(set(self.numbers))) != self.numbers):
            raise ProjectError('請選擇批次內不重複的有效頁次。')
        self.rotation = rotation
        if layout not in ('block', 'auto', 'line'):
            raise ProjectError('請選擇自動版面、單一區塊或單行標題。')
        self.layout, self.region, self.text_range = layout, region, text_range
        if region is not None or text_range is not None:
            if (region is None or text_range is None or base_pages is None or len(self.numbers) != 1
                    or len(region) != 4
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in region)
                    or not 0 <= region[0] < region[2] <= 1 or not 0 <= region[1] < region[3] <= 1):
                raise ProjectError('區域重辨須指定單頁、有效框選範圍及原文字段。')
            baseline = next(p['text'] for p in base_pages if p['number'] == self.numbers[0])
            if (len(text_range) != 2 or any(type(v) is not int for v in text_range)
                    or not 0 <= text_range[0] < text_range[1] <= len(baseline)):
                raise ProjectError('請反白選取要替換的原逐頁文字。')
        self.base_pages = deepcopy(base_pages)
        self.base_issues = deepcopy(base_issues or [])
        self.source_batch = source_batch
        # Preserve the original batch separately from the input of this OCR operation.
        self.publication_baseline = deepcopy(publication_baseline)
        self.candidate_numbers = tuple(self.numbers if candidate_numbers is None else candidate_numbers)
        self.source_fingerprint = deepcopy(source_fingerprint)
        self.preserve_on_failure = preserve_on_failure
        self.settings: dict = dict(line_breaks='original', rotation=rotation,
                                   requested_mode=mode, requested_language=language, layout=layout)
        if region is not None:
            self.settings.update(region=list(region), text_range=list(text_range))
        if mode == 'ocr':
            self.settings.update(self.ocr_settings())
        self.preview, self.start, self.end = preview, start, end
        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self._pages: list[dict] = []
        self._status = 'running'
        self._thread = threading.Thread(target=self._run, name='PDF extraction', daemon=False)
        self._thread.start()

    @property
    def decision_baseline(self):
        """Reject a region against its own input, preserving earlier accepted edits."""
        if self.region is not None:
            return self.base_pages
        return self.publication_baseline if self.publication_baseline is not None else self.base_pages

    @property
    def status(self):
        with self._lock:
            return self._status

    @property
    def pages(self):
        with self._lock:
            return deepcopy(self._pages)

    def cancel(self):
        self._cancel.set()
        with self._lock:
            if self._status == 'running':
                self._status = 'cancelling'

    def wait(self, timeout: float | None = None):
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def ocr_settings(self):
        from .ocr import model_info, MODEL_REVISION
        info = model_info(self.language)
        if not info['ready']:
            raise ProjectError(info['engine_error'] or '缺少或損壞 OCR 語言模型，請先從介面下載／安裝。')
        return dict(language=info['codes'], model_revision=MODEL_REVISION,
                    engine='Tesseract 5 LSTM', dpi=300, max_pixels=25_000_000,
                    psm={'block': 6, 'auto': 3, 'line': 7}[self.layout])

    def _run(self):
        for number in self.numbers:
            if self._cancel.is_set():
                break
            result = dict(number=number, method='ocr' if self.mode == 'ocr' else 'text-layer', text='', status='failed', error='',
                          settings=self.settings.copy())
            try:
                text = ''
                if self.mode != 'ocr':
                    with _native_lock, closing(self.preview.document[number - 1]) as page:
                        with closing(page.get_textpage()) as textpage:
                            text = textpage.get_text_bounded(errors='strict')
                if self.mode == 'ocr' or (self.mode == 'auto' and not any(c.isalnum() for c in text)):
                    result['method'] = 'ocr'
                    result['settings'].update(self.ocr_settings())
                    from .ocr import recognize_page, OcrCancelled, suspicious_lines
                    try:
                        recognition = recognize_page(render(self.preview, number, self.preview.page_count, ocr=True,
                                                rotation=self.rotation),
                                         self.language, self._cancel, layout=self.layout, region=self.region)
                        text = recognition.pop('text')
                        result['settings'].update(recognition)
                        if self.region is not None:
                            if not text.strip():
                                raise ProjectError('區域沒有可用候選，未替換原逐頁文字；請重新框選或檢查語言。')
                            baseline = next(p['text'] for p in self.base_pages if p['number'] == number)
                            begin, end = self.text_range
                            text = baseline[:begin]+text+baseline[end:]
                            result['settings']['suspicious_lines'] = suspicious_lines(text)
                    except OcrCancelled:
                        break
                result['text'] = text
                usable = sum(c.isalnum() for c in text)
                result['status'] = 'success' if usable >= 20 else 'pending'
                if usable < 20:
                    result['error'] = '空白／無可用文字或文字稀少，可能漏正文；請對照頁圖，必要時指定頁強制 OCR。'
                elif '\ufffd' in text or any(unicodedata.category(c) == 'Cc' and c not in '\t\r\n' for c in text):
                    result['status'] = 'pending'
                    result['error'] = '擷取文字含替代符號或異常控制字元，請對照頁圖檢查。'
                if result['settings'].get('suspicious_lines'):
                    result['status'] = 'pending'
                    result['error'] = '中文頁出現可疑英文短行，可能是中文字誤辨；請檢查語言模型，或框選標題區域重試。'
                if result['settings'].get('confidence', 100) < 60:
                    result['status'] = 'pending'
                    result['error'] = 'OCR 信心偏低，請對照原圖與候選；可調整語言或框選局部重試。'
                if self.region is not None and result['status'] == 'success':
                    result['status'] = 'pending'
                    result['error'] = '僅重辨框選區域，其他區域未重新確認；請對照整頁後確認保留或明確略過。'
            except Exception as error:
                if self.region is not None or self.preserve_on_failure:
                    result['text'] = next(p['text'] for p in self.base_pages if p['number'] == number)
                result['error'] = (str(error) if isinstance(error, ProjectError) else
                                   'OCR 辨識失敗，請檢查原頁或模型後重試。' if self.mode == 'ocr' else
                                   '文字層擷取失敗，請檢查頁圖或更換來源。')
            with self._lock:
                self._pages.append(result)
        with self._lock:
            self._status = 'cancelled' if self._cancel.is_set() else 'completed'
