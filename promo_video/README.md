# TFTF Offline Revival — YouTube 英文介绍视频工程 (`promo_video`)

本目录是一套**纯 HTML 幻灯片 + Edge-TTS 英文配音 + Playwright/FFmpeg 1080p 自动成片**工程，用于制作全英文 YouTube 公测介绍视频。

## 一、推荐工作流（边看边改，满意后再出片）

### 第 1 步：预览幻灯片 & 试听 4 款 Edge-TTS 英文音色
在 `d:\Agent\tftf-darabat\promo_video\` 目录下启动一个本地静态预览服务（推荐用 Python，保证浏览器可直接加载音频与视频素材）：

```powershell
cd d:\Agent\tftf-darabat\promo_video
python -m http.server 8765
```
然后浏览器打开：**http://127.0.0.1:8765/deck/index.html**
- 使用键盘 `←` / `→` 或 `Space` 翻页；
- 点击底部 **`📝 Script (EN/ZH)`** 可对照查看每页英文口播稿与中文大意；
- 点击底部 **`🎙️ Edge-TTS Voices`** 可直接试听 4 款微软神经网络英文音色并挑出最喜欢的一款。

### 第 2 步：按需微调文案 & 放入截图/录屏
- **修改文案或口播稿**：直接编辑 [`deck/slides_data.js`](deck/slides_data.js)。
- **填入实机画面**：按 [`media_slots/README.txt`](media_slots/README.txt) 的文件名把 `.png` / `.mp4` 丢进 `media_slots/` 目录，刷新浏览器即可立刻看到真实画面替换占位框。

### 第 3 步：生成全片英文配音与 YouTube 字幕（`.srt`）
挑好音色后运行（例如使用 `en-US-AndrewMultilingualNeural`）：
```powershell
python scripts/generate_tts.py --voice en-US-AndrewMultilingualNeural --rate "+0%"
```
生成后刷新 `http://127.0.0.1:8765/deck/index.html`，点击底部 **`🔊 Play Slide TTS`** 即可逐页核听配音效果。

### 第 4 步：一键自动渲染 1080p YouTube 成片
```powershell
# 输出无硬字幕 MP4 + 独立 YouTube 字幕 output/subtitles.srt（推荐，YouTube 支持 CC 字幕与自动翻译）
python scripts/render_video.py

# 如需把英文字幕直接烧录进画面：
python scripts/render_video.py --burn-subtitles
```
最终产物位于 `output/tftf_revival_intro_en.mp4` 和 `output/subtitles.srt`。
