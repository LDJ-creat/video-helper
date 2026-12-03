# Video Helper 发布指南

适用于同时发布 GitHub Releases 桌面安装包和 GHCR Docker 镜像。维护者通过 PR 合并版本改动，由 GitHub Actions 构建和发布。

## 1. 准备版本

1. 打开 [GitHub Releases](https://github.com/LDJ-creat/video-helper/releases)，确认当前正式版和已占用的 tag，按改动选择下一个版本。兼容性修复通常增加补丁版本，例如 `v2.0.1` → `v2.0.2`。
2. 将 [桌面端 package.json](../apps/desktop/package.json) 和 [Web 端 package.json](../apps/web/package.json) 的 `version` 更新为同一个版本，例如 `2.0.2`。Git tag 使用带 `v` 的版本号。桌面包文件名和客户端更新版本取自桌面端 `version`。
3. 将版本提交加入待发布的 PR，写清用户可见的变化。等待 `Check package versions` 和 macOS、Windows、Linux 的 `desktop-build` 都通过，再合入 `main`。发布合并提交需触发构建，提交消息应避开 `[skip ci]` 和 `[ci skip]`。

Python 后端在 [pyproject.toml](../services/core/pyproject.toml) 中有独立的项目版本。按 [v2.0.1 的发布记录](https://github.com/LDJ-creat/video-helper/pull/11)，桌面发版同步更新桌面端和 Web 端的 package 版本即可。

## 2. 验收合并后的候选包

在 [Actions](https://github.com/LDJ-creat/video-helper/actions/workflows/desktop-build.yml) 找到由 `main` 的 push 触发的 `desktop-build`。核对它对应本次 PR 合入后的提交 SHA，等三平台构建成功并上传 Artifacts。PR 构建用于合并前检查，正式发布使用最终提交对应的产物。

| 平台 | 下载的 Artifact | 解压后使用的安装包 |
| --- | --- | --- |
| macOS | `desktop-macos-latest` | 与设备架构匹配的 `.dmg`，当前构建提供 arm64 |
| Windows | `desktop-windows-latest` | `Video-Helper-Setup-<版本>.exe` |
| Linux | `desktop-ubuntu-latest` | `.AppImage` 或 `.tar.gz` |

GitHub Actions 下载的是外层 ZIP，解压后可找到上表中的安装包。安装候选包后，至少验证首次启动、从上一正式版升级和本次改动的正常入口。涉及下载或分析时，用一条在线链接和一个本地视频分别测试。涉及错误显示时，同时验证对应失败场景和成功请求。记录版本、提交 SHA 和构建链接，便于把结果关联到待发布的产物。

PR 和 `main` 的常规构建会跳过自动 Smoke。需要自动验证时，在 Actions 手动运行 `desktop-build`，将 `run_smoke` 设为 `true`，用 `smoke_source_type` 选择测试输入。Smoke 依赖仓库配置的模型服务凭证。正式发布以通过验收的提交和产物为准。

## 3. 给已验收的提交打 tag

推送 tag 会开始对外分发。桌面工作流默认创建 Pre-release，客户端已开启 [Pre-release 更新](../apps/desktop/src/main.ts)，用户可能在转正式版前收到更新。Docker 工作流也会更新 GHCR 的 `latest`。请在完成候选包验收后执行。

将示例版本号和 SHA 换成本次发布的实际值。先确认 SHA 属于 `origin/main`、两个 package 版本一致，并在 GitHub 核对该 SHA 的构建产物仍可下载。最后一条命令成功且无输出，表示远端没有同名 tag。

```bash
release_version=2.0.2
release_tag="v${release_version}"
release_sha='REPLACE_WITH_TESTED_MAIN_COMMIT_SHA'

git fetch origin main --tags
git merge-base --is-ancestor "$release_sha" origin/main
git show "$release_sha:apps/desktop/package.json"
git show "$release_sha:apps/web/package.json"
git ls-remote --tags origin "refs/tags/$release_tag"
```

核对无误后，在同一个终端创建并推送 tag。

```bash
git tag "$release_tag" "$release_sha" &&
git push origin "refs/tags/$release_tag"
```

| 工作流 | 触发条件 | 产物 |
| --- | --- | --- |
| [desktop-build](../.github/workflows/desktop-build.yml) | PR、推送到 `main` 或 `completed`、手动运行 | 桌面安装包、更新元数据及 CI 测试产物 |
| [desktop-release](../.github/workflows/desktop-release.yml) | 推送 `v*` tag | 按 tag 对应的精确 SHA 下载已有的 `desktop-build` 产物，创建 GitHub Pre-release |
| [docker-build-push-ghcr](../.github/workflows/docker-build-push-ghcr.yml) | 推送 tag、手动运行 | `core`、`web` 的 amd64 / arm64 镜像，发版 tag 同时更新 `latest` |

## 4. 核对产物并转为正式版

1. 等待 `desktop-release` 和 `docker-build-push-ghcr` 都成功，确认两个运行指向本次 tag。检查 GitHub Release 里三平台的安装包齐全，`latest.yml`、`latest-mac.yml`、`latest-linux.yml` 的版本与引用的文件名对应。
2. 检查 GHCR 上的 `ghcr.io/ldj-creat/video-helper-core` 和 `ghcr.io/ldj-creat/video-helper-web`，确认两者都含本次发版 tag 和 `latest`，并支持 amd64、arm64。
3. 编辑 GitHub Release，补齐用户可见的发布说明和适用的安装指引。取消 Pre-release，并设为 Latest。回到 [最新正式版](https://github.com/LDJ-creat/video-helper/releases/latest)，确认页面和下载附件指向本次版本。

### 发布中断时

- **构建或候选包验收失败**：先修复并重新构建，再给验收通过的提交打 tag。
- **发布工作流找不到桌面产物**：先比对 tag SHA 和 `desktop-build` 的 SHA，再检查构建是否成功、Artifacts 是否过期。如果 SHA 正确，恢复同一提交的产物后重跑发布任务。
- **推送 tag 后某条发布任务失败**：分别检查 GitHub Release 和 GHCR 的实际状态。两条工作流并行运行，可能已经发布了部分产物。修复后重跑受影响的任务。需要改代码时，使用新的版本号和 tag。
