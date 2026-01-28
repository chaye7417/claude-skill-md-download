# Markdown 附件下载器 (MD Download)

自动下载 Markdown 文件中的音视频和图片，并本地化嵌入 Obsidian。

## 功能

- 下载 YouTube 视频并嵌入
- 下载 Patreon 视频
- 下载 SoundCloud 音频
- 下载网络图片并本地化
- 可选下载字幕文件
- 批量处理整个目录

## 支持的来源

| 类型 | 来源 |
|------|------|
| 视频 | YouTube, Patreon |
| 音频 | SoundCloud |
| 图片 | 任意网络图片 URL |

## 使用方法

在 Claude Code 中说：
- "下载这个 md 文件里的视频"
- "本地化这篇笔记的图片"
- "下载 YouTube 视频到本地"

## 命令行

```bash
# 自动模式批量处理
python3 md-download.py batch <目录> --auto --quiet --browser chrome

# 仅处理指定类型
python3 md-download.py batch <目录> --types youtube,image --auto
```

## 依赖

- Python 3.x
- yt-dlp
- Chrome 浏览器（用于绕过 bot 检测）

## 作者

[@chaye7417](https://github.com/chaye7417)

## 许可证

MIT
