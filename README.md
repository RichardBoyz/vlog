# Vlog 自動剪輯

把一整個資料夾的實拍素材，剪成可以直接上傳 YouTube 的 4K 60fps Vlog。你決定要用哪幾段、寫什麼字幕，其餘由腳本完成：

- 所有人臉自動霧化
- HDR (HLG) 素材轉成一般螢幕看的 SDR 色彩
- 保留現場環境音，加上程式合成的原創配樂，沒有版權問題
- 片名、地名字卡和結尾動畫
- 中文、英文字幕檔 (SRT)，觀眾可以自己開關
- 上傳影片、字幕和預覽圖到 YouTube（可選）

原始素材只會讀取，不會被修改或搬動。

## 需要的環境

| 項目 | 說明 |
|---|---|
| Windows 10 / 11 | 只在 Windows 11 測試過。字型用系統內建的微軟正黑體 |
| 支援 Vulkan 的顯示卡 | 近幾年的 NVIDIA、AMD、Intel 內顯通常都可以，請先更新驅動程式。只在 NVIDIA 上實測過；有 NVIDIA 時找人臉快很多，約需 5 GB 顯示卡記憶體 |
| 硬碟空間 | 每 1 分鐘成片約 0.5 GB，剪輯時的暫存檔另外要約 1.5 GB |
| [Git](https://git-scm.com)、[ffmpeg](https://ffmpeg.org) 完整版、[uv](https://docs.astral.sh/uv/) | 下面有安裝指令。Python 和套件由 uv 自動準備 |

素材要是橫式、有聲音的影片。DJI 相機的檔名可以直接用編號指定；其他相機也能用，改寫檔名就好。

## 安裝

在 PowerShell 依序執行：

```powershell
winget install Git.Git
winget install Gyan.FFmpeg
winget install astral-sh.uv
```

**關掉 PowerShell 再重新打開**，然後下載專案：

```powershell
git clone https://github.com/RichardBoyz/vlog.git
cd vlog
```

確認安裝成功，最後一行顯示 `ok` 就可以開始：

```powershell
uv run .claude/skills/vlog-edit/scripts/test_make_vlog.py
```

## 剪第一支影片

以下指令都在專案資料夾裡執行。範例的集數叫 `2026-01-01-tainan`，素材在 `D:\影片\2026-01-01`，請換成你自己的。

### 1. 建立這一集的資料夾

```powershell
Copy-Item -Recurse episodes/_template episodes/2026-01-01-tainan
```

### 2. 掃描素材

```powershell
uv run .claude/skills/vlog-plan/scripts/inspect_raw.py episodes/2026-01-01-tainan --source "D:/影片/2026-01-01"
```

打開 `episodes/2026-01-01-tainan/_preview/` 裡的 `sheet_00.jpg`、`sheet_01.jpg`…，每一格左上角寫著「影片編號 秒數」，用來挑要放進影片的片段。

### 3. 寫剪輯清單

用記事本或任何編輯器打開 `episodes/2026-01-01-tainan/edit.json`。裡面已經有一份範例，改成你的素材資料夾、編號、秒數和字幕：

```json
{"clip": "0001", "in": 0.5, "out": 6.5, "zh": "早上的老街還很安靜", "en": "The old street is still quiet"}
```

意思是：用第 0001 支影片的 0.5～6.5 秒，配上這句中英文字幕。所有寫法見[操作手冊](docs/manual.md#editjson-的寫法)。

### 4. 剪出影片

```powershell
uv run .claude/skills/vlog-edit/scripts/make_vlog.py episodes/2026-01-01-tainan
```

第一次還要下載套件，也要從頭計算，在 RTX 5060 筆電上約是片長的 5 倍。之後再改，只會重算有變動的片段。最後出現 `OK` 就完成了，成品都在這一集的資料夾：

| 檔案 | 內容 |
|---|---|
| `final.mp4` | 成片 |
| `subtitles/zh-TW.srt`、`subtitles/en.srt` | 字幕 |
| `chapters.txt` | 章節時間，可以貼到 YouTube 說明欄 |

### 5. 檢查人臉

**上傳前一定要自己從頭看一遍。** 自動偵測可能漏掉側臉、戴口罩或一閃而過的臉。漏掉的補法見[操作手冊](docs/manual.md#人臉沒遮好)。

### 6. 上傳

自己到 [YouTube 工作室](https://studio.youtube.com)上傳，或照 [YouTube 設定](docs/youtube.md)連接帳號，之後用一行指令上傳。預設是私人影片，確認後再公開。

## 用說的完成

`.claude/skills/` 裡有每個步驟的說明，會讀取這個資料夾的程式助理可以代替你做完上面的流程。在專案資料夾打開它，然後說：

> 剪 D:/影片/2026-01-01 的影片

它會看素材、寫剪輯清單、剪出影片並檢查，等你看過成片才上傳。

## 改成你的風格

- `channel.md`：影片規格，例如剪輯結構、字幕風格、哪些要遮。想改就直接改
- `channel.local.md`：自己建立，寫頻道名稱、素材位置和個人偏好。不會進 git

各集資料夾 (`episodes/`) 和 YouTube 憑證 (`.secrets/`) 也不會進 git，**請自己備份**。

## 目前的限制

- 輸出固定是 4K 60fps 橫式，沒有直式或其他解析度
- 字幕固定要寫中文和英文；其他語言可以另外翻譯
- 沒有收音的影片（例如多數空拍機、縮時攝影）不能直接用
- 車牌不會自動遮

## 更多說明

- [操作手冊](docs/manual.md)：剪輯清單的完整寫法、人臉、字幕、預覽圖、結尾動畫、疑難排解
- [YouTube 設定](docs/youtube.md)：連接帳號與上傳
- [影片規格](channel.md)

## 授權

本專案採用 [MIT 授權](LICENSE)，可以自由使用、修改和分享。下列第三方元件依各自的授權：

| 元件 | 授權 |
|---|---|
| [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill)（剪輯工具箱） | MIT |
| [youtube-thumbnail](https://github.com/magnus919/agent-skills)（預覽圖設計與檢查） | MIT |
| [YuNet](https://github.com/opencv/opencv_zoo)（人臉偵測模型） | MIT |
| [Remotion](https://www.remotion.dev)（只有修改結尾動畫時才需要） | 個人和 3 人以下的團隊免費，其他請看[官方授權](https://www.remotion.dev/license) |
