# F5-TTS 整合評估

**建議維持 Kokoro 作為現有離線朗讀路線。F5-TTS 目前適合做非商用、獨立的音色複製試驗。** 產品規格與 Kokoro 規格都把聲音複製列在範圍之外。若目標只是離線、有聲書與字幕，Kokoro 已有 CPU 離線實測與現有流程。若目標新增「用自己的聲音朗讀」，F5-TTS 的參考音條件合成才有足以支持額外開發的差異。營利用途或商業交付應先取得涵蓋該用途的權重授權。[產品規格](pdf-txt-audiobook-video-spec.md#out-of-scope) · [Kokoro 規格](kokoro-local-tts-spec.md#out-of-scope) · [Creative Commons 授權原文](https://creativecommons.org/licenses/by-nc/4.0/legalcode)

本次比對官方文件、上游原始碼、本機 GPU 資訊及專案現有實測。F5-TTS 的繁中聽感、Windows 合成速度與長篇穩定性尚無本機實測。

查核日期 2026-11-21。評估對象為 SWivid 的 `F5TTS_v1_Base` 權重與 `f5-tts` 1.1.22。GitHub 與 PyPI 均將 1.1.22 列為最新正式發行版，PyPI 發行日期為 2026-07-23。 [GitHub 發行紀錄](https://github.com/SWivid/F5-TTS/releases/tag/1.1.22) · [PyPI](https://pypi.org/project/f5-tts/)

## 授權

程式碼採 MIT。官方預訓練權重採 CC BY-NC 4.0，允許符合條款的非商業用途，散布時須遵守姓名標示要求。若要用於商業有聲書或營利影片，應先取得相應的權重授權或另選合適模型。預設的 Vocos 24 kHz 聲碼器模型卡標示 MIT。 [F5-TTS 程式碼授權](https://github.com/SWivid/F5-TTS/blob/1.1.22/LICENSE) · [官方權重模型卡](https://huggingface.co/SWivid/F5-TTS) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/deed.zh-hant) · [Vocos 模型卡](https://huggingface.co/charactr/vocos-mel-24khz)

## Windows 與離線部署

- 上游安裝指南採 Python 3.10 以上，範例用 3.11。Windows 可走 PyTorch CPU 或相容的 NVIDIA CUDA，F5-TTS API 可明確指定裝置。部署需一併確認 PyTorch、TorchAudio、TorchCodec、FFmpeg 與 Vocos。從 TorchAudio 2.9 起，`torchaudio.load` 透過 TorchCodec 解碼，Windows 此路徑需要含共用 DLL 的 FFmpeg。F5-TTS 權重本身約 1.35 GB，另需保留聲碼器與執行環境的空間。 [上游安裝指南](https://github.com/SWivid/F5-TTS#installation) · [套件依賴](https://github.com/SWivid/F5-TTS/blob/1.1.22/pyproject.toml) · [PyTorch Windows 安裝指南](https://pytorch.org/get-started/locally/#windows-installation) · [TorchAudio](https://docs.pytorch.org/audio/stable/generated/torchaudio.load.html) · [TorchCodec](https://github.com/meta-pytorch/torchcodec#installing-torchcodec) · [官方權重檔案](https://huggingface.co/SWivid/F5-TTS/tree/main/F5TTS_v1_Base)
- Python API 可指定本機權重、詞表和聲碼器目錄。先準備這些資源並提供參考音檔逐字稿，就能避開預設的模型下載與 Whisper 自動轉錄路徑。原型可讓獨立 Python 程序重用已載入的模型，並以斷網首跑驗證資源齊備。上游公布的離線 PyTorch RTF 0.1467 來自一張 L20 GPU、16 次推論步數的 F5-TTS Base 測試。Windows CPU 與目標 GPU 的長文吞吐量仍需實測。 [Python API](https://github.com/SWivid/F5-TTS/blob/1.1.22/src/f5_tts/api.py) · [推論實作](https://github.com/SWivid/F5-TTS/blob/1.1.22/src/f5_tts/infer/utils_infer.py) · [上游效能測試](https://github.com/SWivid/F5-TTS#benchmark-results)

## 參考音檔、長文與繁中

- 建議使用短於 12 秒、尾端約留 1 秒安靜的清晰參考音檔，並填寫與錄音一致的逐字稿。上游文件的單次約 30 秒包含參考與生成音訊。1.1.22 實際分段使用 UTF-8 位元組數，依參考稿語速、`22 秒減參考音長` 與速度設定估算。超過預算的單一無可切標點長句仍可能整句送入。API 可輸出 24 kHz WAV，長文應由專案依既有段落獨立合成，另實測段落接點。 [上游推論指南](https://github.com/SWivid/F5-TTS/blob/1.1.22/src/f5_tts/infer/README.md#inference) · [分段及取樣率實作](https://github.com/SWivid/F5-TTS/blob/1.1.22/src/f5_tts/infer/utils_infer.py#L48-L93) · [動態分段預算](https://github.com/SWivid/F5-TTS/blob/1.1.22/src/f5_tts/infer/utils_infer.py#L344-L375)
- 官方權重支援中文及英文。原始論文的中文評測採 Seed-TTS `test-zh`（DiDiSpeech）。推論會把常見漢字轉成帶聲調的漢語拼音，因而可用繁中輸入做實測。台灣華語的讀音與自然度仍待驗證，尤其是多音字、專名、數字日期及中英混讀。上游建議要用中文讀出的數字先展開為漢字。 [官方模型清單](https://github.com/SWivid/F5-TTS/blob/1.1.22/src/f5_tts/infer/SHARED.md#multilingual) · [論文實驗設定](https://arxiv.org/html/2410.06885#S4) · [拼音轉換](https://github.com/SWivid/F5-TTS/blob/1.1.22/src/f5_tts/model/utils.py#L129-L164) · [推論指南](https://github.com/SWivid/F5-TTS/blob/1.1.22/src/f5_tts/infer/README.md#inference)

## 與 ebook2mp4 的契合度

| 判斷項目 | 本專案現況 | F5-TTS 的整合影響 |
|---|---|---|
| Windows 與硬體 | 本次 `nvidia-smi` 查得 GeForce MX350、2,048 MiB VRAM、451.67 驅動，顯示 CUDA 11.0。K01 的 Kokoro 1,109 字元長稿以 CPU 合成，耗時 177.46 秒，音長 260.75 秒，RTF 0.681。 | 現有驅動低於上游 CUDA 12.4／12.8 安裝範例系列的門檻，2 GB VRAM 也使可用性存疑。可用 CPU 做功能試驗，整本書的速度與資源需求須量測。官方 L20 成績無法推估這台機器的效能。 [K01 實測](verification/kokoro-k01/README.md#實測數據) · [NVIDIA 驅動相容性](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html) · [F5-TTS 安裝與基準](https://github.com/SWivid/F5-TTS#installation) |
| 合成和下游 | 試聽與正式製作共用分塊和原音快取。區塊由 FFmpeg 正規化為 24 kHz 單聲道 16-bit PCM，依實際音框數組裝 MP3／SRT，下游沿用批次成品。 | F5-TTS 可接在 `write_speech()`，一塊輸出一份 WAV。專案應維持自己的分塊與停頓契約，實測長句、引號與接點，避免引擎內再切分及混音影響字幕時間或朗讀節奏。 [後端](../ebook2mp4/tts_backend.py) · [共用音訊流程](../ebook2mp4/voice_media.py) · [正式朗讀](../ebook2mp4/narration.py) |
| 設定與續作 | 設定驗證、語音包與本機工作階段目前有 Kokoro 專用分支。快取以文字、服務、模型、音色、語速與處理版本等判定是否可重用。 | 新增參考音色資料。快照及快取識別須涵蓋參考 WAV 內容雜湊、逐字稿、模型／聲碼器版本、前處理與影響合成的參數。修改參考素材時，舊任務須能辨識原版本，快取不能跨設定誤用。字幕與朗讀稿維持原文。 [設定驗證](../ebook2mp4/voice.py) · [快取](../ebook2mp4/voice_media.py) · [續作](../ebook2mp4/workflow.py) |
| 發行與維護 | PyInstaller 主包排除 Torch 等推論依賴。Kokoro 使用獨立語音包，已有套件驗證、常駐 worker、取消及資源釋放的模式。 | 可重用這種隔離方式，以固定版本的選配 worker 供試聽及正式製作共用。現有主包的 FFmpeg CLI 與 TorchCodec 所需的共用 DLL 要各自確認。另驗證空快取離線啟動、取消、閒置卸載及失敗保留舊成品。實際變更會涵蓋設定、試聽與正式製作入口。 [封裝設定](../packaging/ebook2mp4.spec) · [FFmpeg 封裝說明](../packaging/VOICE-NOTICES.md) · [套件管理](../ebook2mp4/kokoro_packages.py) · [程序管理](../ebook2mp4/kokoro_runtime.py) |

### 小規模試驗的採用依據

若確認要做自訂音色，先用有權使用的短錄音與對應逐字稿，將同一批繁中語料交給 Kokoro 與 F5-TTS。可重用 K01 的繁體、多音字、數字日期、中英混讀及長稿樣本，再加入一段實際章節。逐段比對發音、漏讀、重複、裁尾、音色一致性與接點，同時量測冷啟動、暖試聽、章節 RTF、峰值 RAM／VRAM、安裝大小及取消後釋放。音色或音質的改善、可接受的章節工時、離線可靠性和用途授權都成立時，再進入選配整合。 [K01 語料](verification/kokoro-k01/corpus.md) · [K01 聽感表](verification/kokoro-k01/quality-review.md)
