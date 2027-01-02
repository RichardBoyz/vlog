# 操作手冊

第一次使用請先看 [README](../README.md)。這裡是每個步驟的完整說明。指令都在專案資料夾裡執行，`<集數>` 換成你的資料夾名稱，例如 `2026-01-01-tainan`。

- [掃描素材](#掃描素材)
- [edit.json 的寫法](#editjson-的寫法)
- [剪輯指令](#剪輯指令)
- [人臉沒遮好](#人臉沒遮好)
- [字幕](#字幕)
- [標題、說明和預覽圖](#標題說明和預覽圖)
- [結尾動畫](#結尾動畫)
- [疑難排解](#疑難排解)

## 掃描素材

```powershell
uv run .claude/skills/vlog-plan/scripts/inspect_raw.py episodes/<集數> --source "D:/影片/2026-01-01" --date 20260101
```

- `--date` 可以省略；資料夾裡混了好幾天的影片時，用它只取檔名有這個日期的檔案
- 結果在 `episodes/<集數>/`：`_preview/sheet_*.jpg` 是預覽圖，`raw_index.json` 是每支影片的長度、解析度和幀率

挑片段的建議：每段約 3～8 秒，切掉晃動、失焦和伸手按鍵；同一個景拍了好幾支就留最好的；路人正臉很大的畫面盡量避開。

## edit.json 的寫法

整支影片由 `episodes/<集數>/edit.json` 決定：影片由章節 (`chapters`) 組成，章節由片段 (`cuts`) 組成，照順序接起來。

```json
{
  "source": "D:/影片/2026-01-01",
  "date": "20260101",
  "chapters": [
    {"title": "精彩預告", "title_en": "Highlights", "label": false, "bgm": "bright", "cuts": [
      {"clip": "0001", "in": 2.0, "out": 4.5, "note": ["建議開啟字幕觀看", "Best watched with subtitles on"]},
      {"clip": "0003", "in": 5.0, "out": 7.5, "note": ["建議開啟字幕觀看", "Best watched with subtitles on"]},
      {"clip": "0002", "in": 1.0, "out": 6.0, "title": ["台南", "TAINAN"]}
    ]},
    {"title": "老街散步", "title_en": "Old Street", "bgm": "calm", "cuts": [
      {"clip": "0001", "in": 0.5, "out": 6.5, "zh": "早上的老街還很安靜", "en": "The old street is still quiet"},
      {"clip": "0002", "in": 3.0, "out": 9.0}
    ]},
    {"title": "海邊夕陽", "title_en": "Sunset by the Sea", "bgm": "dreamy", "cuts": [
      {"clip": "0003", "in": 0.0, "out": 6.0, "zh": "傍晚走到海邊", "en": "At the seaside by evening", "span": 2},
      {"clip": "0003", "in": 8.0, "out": 14.0, "fade_out": true},
      {"end_card": true}
    ]}
  ]
}
```

路徑用 `/`，不要用 `\`。最後一個項目後面不能有逗號。

最外層：

| 欄位 | 說明 |
|---|---|
| `source` | 素材資料夾 |
| `date` | DJI 檔名裡的拍攝日。一支影片用到好幾天的素材時不要寫；編號重複會停下並說明 |

每個章節：

| 欄位 | 說明 |
|---|---|
| `title`、`title_en` | 章節名稱，會出現在畫面左下角的地名字卡和 `chapters.txt` |
| `label` | 設 `false` 就不顯示地名字卡，用在開場預告 |
| `bgm` | 配樂風格：`calm` 平靜、`bright` 明亮、`curious` 好奇、`lofi` 慵懶、`driving` 有衝勁、`dreamy` 夢幻。相鄰章節寫一樣就接續同一首。也可以寫自己的音樂檔，例如 `assets/bgm/song.mp3`：從這章開頭播一次、不循環，播完就只剩現場聲。寫 `none` = 這章不放音樂 |
| `bgm_seed` | 選填，只用在內建風格。寫任意文字，同樣的文字會做出同一首曲子 |

每個片段：

| 欄位 | 說明 |
|---|---|
| `clip` | DJI 影片寫檔名裡的四位數編號，例如 `"0104"`；其他相機寫不含副檔名的檔名，例如 `"IMG_0012"`；自己做的動畫寫從專案資料夾開始的路徑，例如 `"episodes/<集數>/ranking.mp4"`（2026-12-30），重做時要換檔名，不然會沿用舊的 |
| `in`、`out` | 原始檔的秒數 |
| `title` | 燒在畫面正中央的片名 [大字, 小字]，小字可以不寫（`["第二天"]`），用在開場最後一段和分隔日期的片名卡 |
| `note` | 畫面下方的提示 [中文, 英文]；相鄰片段寫一樣的就連續顯示，例如開頭的 CC 字幕提示 |
| `fade_in`、`fade_out` | 從黑淡入、淡出到黑；整支的頭尾會自動加 |
| `end_card` | 只寫 `{"end_card": true}`，放在最後一段：黑底播放 7 秒共用結尾動畫，配樂照常 |
| `zh`、`en` | 這段的字幕，兩個都要有。`span` = 停留幾段（預設 1）。太短讀不完、太長會停止並說明 |
| `volume` | 環境音增減幾 dB（預設已自動拉齊，突然變大的聲音也會壓低，換片段時前後兩段重疊 0.3 秒接過去），例如風聲太大用 `-8` |
| `not_faces` | 誤判的區域 `[[x, y, 寬, 高]]`（0～1 的比例，左上角起算），例如佛像、鹿；可再加起訖秒數（從這一段的開頭算）`[x, y, 寬, 高, 起, 訖]` |
| `blur` | 手動霧化的區域 `[[x, y, 寬, 高]]`，可加起訖秒數（從這段開頭算）`[x, y, 寬, 高, 0, 1.5]` |
| `blur_path` | 會移動的手動霧化 `[[寬, 高, [秒, 中心x, 中心y], [秒, 中心x, 中心y], …]]`，兩點之間等速移動 |

位置都用 0～1 的比例，從畫面左上角算起：`[0.5, 0, 0.5, 1]` 是右半邊。

YouTube 要顯示章節，至少要有 3 個、每個至少 10 秒，第一個從 00:00 開始。

## 剪輯指令

```powershell
uv run .claude/skills/vlog-edit/scripts/make_vlog.py episodes/<集數>
```

| 加在後面 | 作用 |
|---|---|
| （不加） | 剪出完整影片、字幕和章節 |
| `--subs` | 只重寫字幕和章節，幾秒就好 |
| `--only 0001 0003` | 只算這幾支素材的片段，方便檢查；結果在 `_work/` |

- 算好的片段存在 `_work/`，沒改過的會沿用。影片定案後可以刪掉整個 `_work/` 省空間，下次會重新計算
- 中途關掉也沒關係，再執行一次會接著做，也不會留下壞掉的 `final.mp4`
- 完成時會自動檢查解析度、幀率、長度和音量，但**不會檢查人臉有沒有遮好**

## 人臉沒遮好

偵測範圍大約是 4K 畫面裡 16 像素寬以上的臉。漏掉或遮錯時，在 `edit.json` 那個片段加上：

| 狀況 | 做法 |
|---|---|
| 漏掉的臉，幾乎不動 | `"blur": [[0.42, 0.30, 0.05, 0.10]]` |
| 只在某幾秒出現 | `"blur": [[0.42, 0.30, 0.05, 0.10, 0, 1.5]]`，最後兩個數字是起訖秒數 |
| 漏掉的臉會移動 | `"blur_path": [[0.05, 0.10, [0, 0.20, 0.35], [2.5, 0.60, 0.35]]]`，寬、高，然後是幾個「秒、中心 x、中心 y」 |
| 把佛像、海報當成臉 | `"not_faces": [[0.5, 0, 0.5, 1]]` |
| 臉太多遮不完 | 換一段素材，或剪短 |

秒數都從這個片段的開頭算起。改完重新執行剪輯指令，只會重算這一段。

## 字幕

中文和英文寫在 `edit.json` 的 `zh`、`en`，不要直接改 `.srt`，下次剪輯會被蓋掉。中文一條最多 22 字，英文每行最多 42 字元、最多兩行；停留時間太短讀不完，腳本會停下並告訴你是哪一段。

檢查字幕檔：

```powershell
uv run .claude/skills/vlog-subtitles/scripts/srt_tools.py validate episodes/<集數>/subtitles/zh-TW.srt
```

要加日文、韓文等其他語言，做法見 [vlog-subtitles](../.claude/skills/vlog-subtitles/SKILL.md)。

## 標題、說明和預覽圖

- `metadata.json`：YouTube 的標題、說明和標籤。說明裡貼上 `chapters.txt` 的內容，YouTube 就會顯示章節
  - `title`、`description` 是中文版，`localizations.en` 裡的是英文版，章節名稱各用各的語言。YouTube 依觀眾的語言自動換
  - `subtitleLanguages` 列出的語言都要有標題和說明，缺了上傳時會停下
  - 說明第一行寫字幕提醒，收合時也看得到
- `thumbnail.jpg`：預覽圖，自己做好放進這一集的資料夾。16:9、至少 1280x720、2 MB 以內。從成片截圖，人臉就已經遮好

檢查預覽圖的尺寸和大小，並產生縮小後的樣子：

```powershell
uv run --with pillow .claude/skills/youtube-thumbnail/scripts/thumbnail_preflight.py episodes/<集數>/thumbnail.jpg --proof-dir episodes/<集數>/_preview
```

設計建議見 [youtube-thumbnail](../.claude/skills/youtube-thumbnail/SKILL.md)。

## 上傳前預覽

```powershell
uv run .claude/skills/vlog-edit/scripts/preview_page.py episodes/<集數>
```

把這支成片的標題、章節和字幕存一份給預覽頁用，並做好 1080p 手機版（成片沒變就不重做）。重新剪輯、改字幕或改標題說明後要再跑一次，然後重新整理預覽頁。

預覽頁只看存好的那一份（2026-12-30），所以從開始剪下一版，到這個指令跑完為止，電腦和手機看到的都是舊版。新片換上、手機版還沒做好的那幾分鐘，電腦也會先播舊版的 1080p。

點兩下專案資料夾裡的 `開啟預覽.cmd`，所有集數都在同一個地方看（2026-12-29）：

- 頁面最上面的「集數」選單可以切換各集，電腦和手機都能換；一打開是最新一集。新做好的集數重新整理就會出現
- 已經刪掉成片或還沒剪好的集數也會列出來，但不能選
- 電腦的瀏覽器會自動打開預覽頁，播 4K 原片。可以套中文、英文或雙語字幕，點章節跳到那一段
- 手機開著 Tailscale、和電腦登入同一個帳號，就能打開視窗裡的 `http://….ts.net/`，播 1080p 小檔，在家在外都能用。只有同一個帳號的裝置看得到
- 在家也可以不開 Tailscale，手機連同一個 Wi-Fi，打開視窗裡的 `http://192.168.…:8765/`（2026-12-29）。沒有密碼，同一個 Wi-Fi 上的人都能看和改意見，所以只在 Windows 設成「私人網路」的網路開放；公用網路（咖啡廳、飯店）不會開
- 手機盡量固定用同一個網址：還沒同步的意見是跟著網址存在手機裡的
- iPad 和 iPhone 要 iOS 15.4 以上。頁面跑不起來時會直接寫出原因，不會整頁空白（2026-12-31）
- 關掉視窗，電腦和手機的預覽就一起停止

**邊看邊記意見**：按下面五顆按鈕之一，影片會暫停並記下時間。寫完直接按播放，或按 `Ctrl+Enter`。新加的意見排在最上面。

| 按鈕 | 快速鍵 | 寫什麼 |
|---|---|---|
| 加字幕 | `1` | 直接寫要放上去的字，不用寫「幫我加上」 |
| 改字幕 | `2` | 直接寫改成什麼；上面會列出那一刻原本的字幕 |
| 刪整段 | `3` | 不用寫。刪掉的是畫面停住的那一個片段，所以按的時候要還在那一段裡 |
| 刪部分 | `4` | 寫要刪哪一部分，例如「前面走路的地方」 |
| 其他 | `5` 或 `N` | 剪接、聲音、畫面，或任何說明 |

類別記錯了，可以在那則意見上改。`意見.json` 裡的 `kind` 是 `add`（加字幕）、`edit`（改字幕）、`cut`（刪整段，文字可以是空的）、`trim`（刪部分），沒有就是其他（2026-12-30）。

- 手機和電腦的意見會互相同步（約 5 秒內），並自動存進各集自己的 `意見.json`，每一則都附時間、章節、當時的字幕和成片版本。剪輯的人直接讀這個檔案，不用匯出
- 連不到電腦時，意見先存在那台裝置的瀏覽器裡，連上後自動補存
- 兩邊同時改同一則，留下最後改的那一版；刪除會同步到兩邊
- 改好新版後，按「全部刪除」再開始記

**畫面設計**（2026-12-29）：控制項用 shadcn/ui。

- 背景是中性灰，才不會影響判斷影片的顏色；深淺色跟著系統
- 全頁只有一個顏色，蠟筆黃，只代表「意見」。正在播的章節用深淺和粗細表示
- 影片下方的行程軌把每一章照長度排開、依天分組，意見會標在對應的時間上。點軌道就跳到那個時間；點黃點，影片會停在那一刻，並捲到那則意見。幾個黃點疊在一起時，再點一次換下一則
- 播放到有意見的時間，會自動標出那一則並捲到看得見的地方。正在打字、選類別、確認刪除時不動；剛捲過清單的 4 秒內只標出、不捲動；開著「章節」或「標題說明」時不會切走；手機橫拿時也只標出，因為影片沒有固定在上方（2026-12-30）
- 手機直拿往下滑時，影片固定在最上面、記意見的五顆按鈕排成一列固定在最下面，不收進選單，每一種都按一下就記好（2026-12-30）

直接用不需要安裝 Node.js。想改頁面時，改 `.claude/skills/vlog-edit/preview/src/`，再重新產生 `page.html`：

```powershell
npm --prefix .claude/skills/vlog-edit/preview ci
npm --prefix .claude/skills/vlog-edit/preview run build
```

## 結尾動畫

直接用不需要安裝任何東西。想改文字、字體或顏色時才需要 [Node.js](https://nodejs.org) 24：

```powershell
npm install --prefix .claude/skills/vlog-edit/endcard
```

修改 `.claude/skills/vlog-edit/endcard/index.jsx` 後重新輸出（第一次會下載約 130 MB 的瀏覽器）：

```powershell
node .claude/skills/vlog-edit/endcard/render.mjs .claude/skills/vlog-edit/endcard/endcard.mp4
```

之後剪的影片就會用新的結尾。長度要維持 7 秒。

## 疑難排解

| 訊息或狀況 | 處理 |
|---|---|
| 找不到 `uv`、`git`，或 `ffmpeg or ffprobe not found` | 安裝後要關掉 PowerShell 重新打開 |
| `this ffmpeg has no libplacebo filter` | 安裝的是精簡版，改裝完整版：`winget install Gyan.FFmpeg` |
| `no Vulkan graphics device` | 更新顯示卡驅動程式 |
| `source folder not found` | `edit.json` 的 `source` 路徑不對 |
| `0 files match` | 找不到這個編號：檢查 `clip`、`date` 和素材資料夾 |
| `2 files match` | 有兩支影片編號相同，加上 `date` |
| `is not inside the clip` | `in`、`out` 超出影片長度，或片段太短（至少約 0.4 秒） |
| `is too short to read` | 字幕停留時間不夠：縮短文字、拉長片段，或用 `span` 跨到下一段 |
| `JSONDecodeError` | `edit.json` 格式有錯，常見是多或少一個逗號、引號。訊息裡有行號 |
| 剪到一半失敗 | 直接再執行一次；同一個片段一直失敗，就把 `out` 縮短 0.1 秒 |
| 顏色或字型和預期不同 | 字型需要 Windows 內建的微軟正黑體 |
