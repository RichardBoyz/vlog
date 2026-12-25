---
name: vlog-subtitles
description: 檢查 vlog-edit 產生的 zh-TW.srt 和 en.srt，需要時再翻譯成其他語言的 SRT 軟字幕（如 ja.srt、ko.srt）供上傳 YouTube CC。使用者說「翻譯字幕」「多國語言字幕」「檢查 SRT」時使用。
---

# 多國語言 SRT 字幕

本專案採用 **YouTube 軟字幕（SRT）**，讓不同國家觀眾可自由切換語言或關閉字幕，**不把敘事字幕燒死在影片裡**。

中文和英文寫在 `edit.json`，由 `make_vlog.py` 一起產生，改字也改那裡再跑 `--subs`。下面的翻譯步驟只用在其他語言。

## 步驟

### 1. 驗證並修正主字幕 `zh-TW.srt`

```bash
S=.claude/skills/vlog-subtitles/scripts/srt_tools.py
uv run $S validate episodes/<集數>/subtitles/zh-TW.srt
```

時間有問題就改 `edit.json`，不要直接改 SRT（下次會被蓋掉）。

### 2. 翻譯其他語言（保留 100% 一致的時間軸）

1. 抽出主字幕純文字 JSON：
   ```bash
   uv run $S extract episodes/<集數>/subtitles/zh-TW.srt episodes/<集數>/subtitles/_zh-TW.json
   ```
2. 結合 `notes.md` 與上下文，翻譯出自然、口語、適合 Vlog 閱讀節奏的目標語系 JSON（例如 `_ja.json`、`_ko.json`），保留原本的 `id` 與數量。
   - **翻譯原則**：
     - 保持短句與生活感，不要機翻長句
     - 日本地名／店名用當地慣用的羅馬拼音
     - 每條維持 1～2 行，避免在手機上爆版
3. 回填精準時間軸生成目標 SRT 並驗證：
   ```bash
   uv run $S apply episodes/<集數>/subtitles/zh-TW.srt episodes/<集數>/subtitles/_ja.json episodes/<集數>/subtitles/ja.srt
   uv run $S validate episodes/<集數>/subtitles/ja.srt --reference episodes/<集數>/subtitles/zh-TW.srt
   ```
4. 全部語系驗證通過後，刪除暫存的 `_*.json` 檔。

## 檔名規範（YouTube 語系代碼）

`subtitles/` 底下檔名直接使用 BCP-47 語系代碼，`youtube-upload` 會自動依檔名辨識語言：
- `zh-TW.srt`（繁體中文）
- `en.srt`（English）
- `ja.srt`（日本語）
- `ko.srt`（한국어）
- 其他可選：`zh-CN.srt`、`es.srt`、`fr.srt`、`th.srt`、`vi.srt`
