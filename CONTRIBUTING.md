# Contributing · 参与贡献

Use a fresh environment and run the [validation commands](docs/validation.md). Keep feature changes focused. For editor changes, report the editor version, target folder behaviour and the checks run after reloading. For video changes, include the frame rate, rotation, colour metadata and the first frame where behaviour changes.

Use synthetic fixtures or your own cleared material. Keep private footage, absolute paths, job files, engine assets and credentials out of patches. Use `runs/` for generated output. For an issue that needs a frame, a minimal reproducible synthetic example is preferable to an entire project.

The repository contains an agent skill. Keep [SKILL.md](SKILL.md) concise, put detailed procedures under `references/`, and update the English and Chinese entry points together. Exercise both languages with the same inputs and confirm that switching preserves the current view.

请在独立环境运行[验证步骤](docs/validation.zh-CN.md)。界面和文档同时维护中英文，切换语言后核对帧号和当前视图。报告编辑器版本、目标目录和重开结果。提交时移除私人素材、绝对路径、工程、凭据和本地日志。

## Verify the public package · 核对外发包

Review each public filename in `tools/public-files.txt`. Keep the list sorted. Include only cleared assets. Run `python tools/public_package.py --check-index --out ../candidate.zip` after staging the intended changes. The tool compares every staged filename and byte with the allowed content, checks local Markdown targets, and reads back a fresh archive. Omit `--check-index` in a checkout without Git. No command here publishes anything.

逐项审查 `tools/public-files.txt`，保持排序。暂存后运行 `python tools/public_package.py --check-index --out ../candidate.zip`，确认文件清单、内容、文档链接与压缩包。没有 Git 的解压目录可省略 `--check-index`。发布前仍须人工复核素材来源和私有信息。

## Versioning · 版本管理

Keep the development version in `VERSION` unchanged during routine work. Group changes under [Unreleased](CHANGELOG.md). Update the version, release links and changelog together when preparing a release.

日常开发沿用 `VERSION` 中的开发版本，改动统一记入[未发布](CHANGELOG.md)。准备正式发布时，同步更新版本号、下载链接与变更记录。
