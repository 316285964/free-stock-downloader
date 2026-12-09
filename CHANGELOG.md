# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-12-09

### Added
- 7 个实测可用来源：Pexels / Pixabay（官方 API）、Wikimedia Commons（逐文件许可）、
  Freesound（CC0 优先）、360 图片、Bing 图片（unknown 许可标注）、Mixkit
- provenance.json 溯源台账：source / page / url / author / license / 宽高 / 时长 / md5 / 时间
- 真实解码校验（PIL / ffprobe）与文件头魔数检查，校验失败即删除
- md5 + URL 双重去重，跨关键词硬链接复用（`.md5index.json`）
- `--verify-existing` / `--prune` 台账账实巡检（缺失 / md5 漂移 / 解码失败 / 字段漂移回写）
- 中英文关键词自适应来源顺序、中文长尾词退词重试、CJK 二字组相关性过滤
- 质量旋钮：`--min-width` / `--orientation` / `--min-duration`
- 合规旋钮：`--licensed-only`、unknown 许可汇总警告（按目录全量统计，重跑不刷零）
- `--dry-run` / `--list-sources` / `--json` / 明确退出码
- 429 按 Retry-After 退避、.part 原子落盘、每源独立失败隔离
- 来源跳过提示按类型精确化（图片/视频需 API Key、音乐需 Playwright，不再串提示）
- `resolve()` 适配器钩子（页面链接 → 直链）
- 手动模式站点清单（references/manual-sites.md）与 Mixkit 分类映射（references/genre-mapping.md）
- 35 个离线测试（解析器 / 质量过滤 / 相关性 / 巡检 / CLI 退出码 / 重试 / 跨关键词复用）

### Fixed
- 中文 Windows GBK 控制台/管道下输出 emoji 崩溃（stdout/stderr 强制 UTF-8 + replace）
- ffprobe 输出按系统 locale（cp936）解码导致中文路径下音视频校验误报（显式 UTF-8 解码）
- 输出文件夹搬迁后巡检整目录误报 missing（记录路径失效时就近修复回写）
- `except ValueError` 误吞 UnicodeError 伪装成参数错误（编码错误恢复为可见异常）
- SKILL.md frontmatter 非法 YAML（description 内冒号）