# md-download 使用说明

## 快速使用（推荐）

```bash
# 最省 token：自动模式 + 静默输出
python ~/.claude/skills/md-download/md-download.py batch <目录> --auto --quiet --skip-patreon-refs

# 示例
python ~/.claude/skills/md-download/md-download.py batch . --auto -q --skip-patreon-refs --browser chrome
```

输出示例：`[OK] 5 files | 12 ok | 0 failed | 2 skipped`

## 命令

| 命令 | 用途 |
|------|------|
| `scan <file.md>` | 扫描单文件，生成 JSON 计划 |
| `run <plan.json>` | 执行 JSON 计划 |
| `batch <目录>` | 扫描+执行整个目录 |

## 选项

| 选项 | 说明 |
|------|------|
| `--auto` | 跳过预览，直接执行 |
| `--quiet` / `-q` | 静默模式，只输出一行摘要 |
| `--dry-run` | 预览模式，不实际下载 |
| `--skip-patreon-refs` | 跳过 Patreon 引用链接 |
| `--types youtube,image` | 只处理指定类型 |
| `--browser chrome` | Patreon cookies 来源 |
| `--subs en,zh-Hans` | YouTube 字幕语言 |

## 支持的媒体类型

- `image` - 网络图片 (curl)
- `soundcloud` - SoundCloud 音频 (yt-dlp)
- `youtube` - YouTube 视频 (yt-dlp)
- `patreon` - Patreon 视频 (yt-dlp + cookies)

## Token 节省对比

| 模式 | 输出行数 |
|------|----------|
| 默认（详细） | ~50 行 |
| `--auto --quiet` | 1 行 |
