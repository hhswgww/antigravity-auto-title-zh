# Antigravity Auto Title Chinese (`auto-title-zh`)

一个用于 **Google Antigravity** 的轻量级生命周期 Hook 插件：每当新对话自动生成英文总结标题时，自动将其翻译为自然、得体的中文标题并同步更新到侧边栏。

## ✨ 核心特性

- **零依赖原生运行**：纯 Python 3 标准库实现（`/usr/bin/python3`），无需安装 Node.js 或任何第三方依赖，完美兼容 macOS GUI 极简环境变量。
- **守护进程自动发现**：自动扫描 `~/.gemini/antigravity/daemon/hub_*.json` 获取当前活跃 Language Server 端口与 CSRF Token，突破 Hook 子进程无环境变量注入的限制。
- **异步后台监听（Watcher）**：由于 Antigravity 通常在回复结束后 1~3 秒异步生成英文标题，插件会在 `Stop` / `PostInvocation` 触发时启动非阻塞后台 Watcher，毫秒级响应并捕获新生成的英文标题。
- **技术术语润色词表**：内置常见 AI/开发词汇词表（如 `Antigravity`、`Gemini`、`PR`、`Edge 浏览器`、`代码模型` 等），避免生硬直译。
- **历史会话顺带兜底**：每次触发时顺带检查最近 10 条会话，确保遗漏的英文标题也能自动补齐翻译。

## 📦 安装方法

将本仓库克隆到 Antigravity 的本地插件目录即可生效：

```bash
git clone https://github.com/hhswgww/antigravity-auto-title-zh.git ~/.gemini/config/plugins/auto-title-zh
chmod +x ~/.gemini/config/plugins/auto-title-zh/auto-translate.py
```

安装完成后，无需重启 Antigravity，下次对话结束时即可自动生效。

## ⚙️ 工作原理

1. **Hook 触发**：通过 `hooks.json` 注册 `Stop` 和 `PostInvocation` 生命周期事件。
2. **连接服务**：读取 `~/.gemini/antigravity/daemon/hub_*.json` 中存活的 Language Server 实例。
3. **翻译与更新**：
   - 若当前会话已有英文标题，立即调用翻译接口并经术语词表润色后，通过 `product.v1.ConversationService/UpdateConversation` 更新标题。
   - 若标题尚未生成，则以 `start_new_session=True` 派生后台 Watcher 进程，在接下来的几秒内轮询捕获英文标题并完成更新。
4. **本地缓存**：已翻译的会话 ID 会记录在 `~/.gemini/antigravity/plugin_data/auto-title-zh/cache.json`，避免重复请求。

## 🔍 调试与日志

插件运行日志输出在 `/tmp/auto-title-zh.log`，可通过以下命令实时查看：

```bash
tail -f /tmp/auto-title-zh.log
```
