---
name: portless-local-dev
description: 为 AgentPhilosophy central package 判断、按需安装和改造 Portless 本地开发入口；适用于 localhost 端口冲突、多个本地服务、monorepo/worktree、浏览器验收、移动设备联调、Tailscale 分享或需要稳定 .localhost URL 的任务。
---

# Portless local dev

Portless 官方仓库：https://github.com/vercel-labs/portless

本封装已审阅并锁定 Portless 上游 revision `c67c4220f8e0442144f8f52470b79ed675e16d31`，对应正式标签 `v0.19.0`、package version `0.19.0`：项目内安装需要 Node.js 24+；用 Bun 跑 HTTPS 代理时还需要 Bun 1.4.4+。该 revision 在非 LAN 模式下只监听 `127.0.0.1` 和 `::1`，显式启用 LAN 时才监听所有网卡；同时包含 `portless doctor`、`portless env`、设备 CA 扫码接入、HTTP/2 Host 转发、WebSocket、IPv6 upstream、worktree 前缀、多 TLD、多段自定义 TLD、sudo 状态目录，以及 Windows/WSL 双侧 CA 信任修复。

## 何时使用

在以下场景优先评估 Portless，但不要默认安装或改造项目：

- 项目有 Web、API、docs、admin、storybook、Expo、React Native 或其他本地 dev server。
- 多个服务需要同时启动，端口容易冲突或被 agent 猜错。
- Browser/Playwright/e2e 验收需要稳定 URL，而不是随机或记忆中的 `localhost:3000`。
- monorepo、Turborepo、pnpm workspace、git worktree 需要给不同 app 或不同工作区稳定命名。
- OAuth callback、CORS、cookie、localStorage、Tailscale 分享或真实移动设备联调依赖稳定 origin。

如果仓库没有本地 Web/API/移动调试服务，不要为了使用 Portless 引入 Node 工具链；只在用户明确要求时记录“不适用”和原因。

## 接入深度决策

先按项目具体情况选择最低有效接入深度：

| 项目情况 | 推荐做法 |
| --- | --- |
| 没有本地 Web/API/移动调试服务 | 不接入，只说明 Portless 不适用 |
| 只是当前任务需要浏览器验收 | 使用已有全局或项目内 Portless 做一次性 `portless run`，不改文件 |
| 团队要稳定复用 URL | 加 dev dependency，新增 `dev:portless` 或等价非破坏性脚本 |
| monorepo、多 app、多 worktree | 用根 `portless.json` 或各 package `"portless"` 命名 |
| Docker Compose、数据库、mock server、固定端口服务 | 用 `portless alias <name> <port>`，不要重写服务拓扑 |
| 手机、同网段设备、Tailscale 分享 | 先确认权限、网络和暴露面，再开启 LAN/Tailscale/Funnel |

不要把 Portless 改造成唯一启动方式。保留原命令，并让用户能用 `PORTLESS=0` 或 `dev:raw` 回退。

## 先判断项目现状

1. 读取根目录和相关子目录的 `AGENTS.md`、README、`package.json`、workspace 配置、`turbo.json`、Docker Compose、dev 脚本和测试入口。
2. 确认包管理器：优先遵循已有 lockfile 和脚本，不混用 npm/pnpm/yarn/bun。
3. 找出真实启动命令、服务边界和期望主机名；主机名必须由项目名、包名或目录名转成小写 ASCII slug，例如 `web.myapp.localhost`、`api.myapp.localhost`，不要直接使用包含空格、中文或特殊字符的展示名。
4. 判断框架是否读取 `PORT` 环境变量；Portless 会自动处理常见框架，但自定义 server 仍应显式读取 `process.env.PORT`。
5. 判断是否已有全局 `portless` 或项目内依赖；只有需要团队复用、写脚本或锁版本时才修改 package 文件。
6. 写改造前先保留一个无 Portless 的直接启动路径，便于 `PORTLESS=0`、`pnpm run dev:app` 或 `pnpm run dev:raw` 回退。
7. 排障先运行只读的 `portless doctor`，再根据它报告的 Node、状态目录、代理、路由、域名解析、CA 信任或 LAN 前置条件处理，不先做提权或清理。

## 服务命令与退出边界

- workspace 根目录可读 `turbo.json` 或 `turbo.jsonc` 时，复用 Turbo 编排并保留任务顺序；根 Portless 配置 `"turbo": false` 可改为直接启动。
- `hosts sync` 对当前路由与 hosts 托管条目做对账；读取失败时拒绝写入，每次写后验证，无路由时移除失效托管条目。注册后域名仍无法解析时会提示。
- wildcard 模式精确路由优先，多个父路由匹配时选择最长父域；端口可用性同时检查 IPv4/IPv6 的 loopback 与全网卡地址。
- `0.19.0` 新增 `portless env`、可重复 `--name`、shell completion、设备 CA 扫码、`worktree.flat`/`worktree.base`、`.config/portless.json`、NetBird/`--tailscale-service`/`--tailscale-port`，以及 MagicDNS 关闭时的 Tailscale HTTP 回退；证书带 Name Constraints，`/etc/hosts` 原子写入，Linux Chrome NSS 信任库也会更新。
- 0.19.0 可为以框架或已知 runner 开头的 package 服务脚本注入端口参数，包括 Vite、VitePlus、VitePress、Astro、React Router、Angular、Expo、React Native 和 Wrangler；只针对 dev/serve/preview/start 等服务命令，不给 build/test/check 注入。Turborepo 根任务由 Turbo 启动时，读取 `PORT`/`HOST` 或把根配置的 `turbo` 设为 `false`，不要重复注入 flags。Turbo 默认严格环境会丢掉 `PORTLESS`/`PORTLESS_*`，需要这些变量时在 `turbo.json` 加 `"globalPassThroughEnv": ["PORTLESS", "PORTLESS_*"]`。
- 复合命令、尾部注释、自有 `--`、环境变量前缀、委托其他 script、script 前 runner flags 和未知 CLI 语法不保证自动注入；这些场景显式传递端口。Expo 的 localhost/lan/tunnel 模式仍需保留。
- 第一次 Ctrl+C 等待服务进程树退出，后续中断继续转发；验收时检查后代进程退出和端口释放。
- Windows startup service 无执行时限，已有 Task Scheduler 定义通过原子替换更新；执行此类系统配置前说明实际影响并沿用当前授权。

## 安装策略

- 全局安装适合个人机器和多项目协作：`npm install -g portless@0.19.0`。
- 项目内安装适合团队锁版本：使用项目包管理器添加 dev dependency，例如 `npm install -D -E portless@0.19.0`、`pnpm add -D -E portless@0.19.0`、`yarn add -D -E portless@0.19.0` 或 `bun add -d --exact portless@0.19.0`。
- Portless 需要 Node.js 24+，且仍是 pre-1.0；项目内安装时应锁版本并记录升级影响。
- 不使用一次性的 `npx portless`、`pnpm dlx portless` 或类似远程临时执行方式；如果是项目依赖里的本地二进制，可通过 package script 调用。

## 改造模式

单应用项目可先做非破坏性脚本：

```json
{
  "scripts": {
    "dev": "next dev",
    "dev:portless": "portless run next dev"
  },
  "portless": { "name": "myapp" }
}
```

如果只是当前任务需要稳定 URL，优先保留项目文件不变，让 agent 和验收命令显式运行：

```bash
portless
portless run --name myapp pnpm dev
```

Turborepo 或 workspace 在需要长期复用时再写入 package 配置：

```json
{
  "scripts": {
    "dev": "portless",
    "dev:app": "next dev"
  },
  "portless": { "name": "web.myapp", "script": "dev:app" }
}
```

多 app 或多 worktree 场景可在根目录放 `portless.json` 统一命名：

```json
{
  "apps": {
    "apps/web": { "name": "web.myapp" },
    "apps/api": { "name": "api.myapp" }
  }
}
```

Docker、数据库、mock server 或其他固定端口服务优先使用 alias：

```bash
portless alias api.myapp 8080
portless alias --remove api.myapp
```

多服务代理：

- 前端代理到另一个 Portless app 时，目标写稳定 URL，例如 `https://api.myapp.localhost`。
- Vite、webpack-dev-server 等代理必须设置 `changeOrigin: true`，否则可能触发代理循环。
- 单独运行在 Portless 外部的 Node 进程访问 HTTPS Portless app 时，按需要配置 `NODE_EXTRA_CA_CERTS=~/.portless/ca.pem`，或在本地调试中改用 `--no-tls`。

## 常用命令

```bash
portless --version
portless doctor
portless doctor --json
portless doctor --lan
portless trust
portless trust --device
portless env
portless env API_URL=api
portless list
portless get myapp
portless get myapp --json
portless list --json
portless prune
portless hosts sync
portless proxy start
portless proxy start --no-tls
portless proxy start --unprivileged
portless proxy start --lan
portless proxy start --tld localhost --tld test
portless proxy start --tld dev.example.com
PORTLESS_TLD=localhost,test portless proxy start
PORTLESS_LAN=0 portless proxy start
portless myapp --tailscale pnpm dev
portless myapp --funnel pnpm dev
portless myapp --cloudflare pnpm dev
portless completion zsh
portless compose up
portless compose down
portless mcp
portless service install
PORTLESS=0 pnpm dev
```

`portless run --prefix <label>` 可显式设置 worktree 前缀；`--no-worktree` 跳过 worktree 命名。`portless get/list --json` 适合脚本或 agent 读取，`doctor --json` 给出只读诊断（含代理 PID 与失败计数）。`compose up/down` 为 Docker Compose 服务建立和清理路由；MCP 默认只提供路由查询与 alias 管理，启动开发服务仍由 shell 命令完成。`portless env` 给兄弟进程导出 CA、LAN 和 URL。

新版本会严格拒绝不属于当前命令的全局 flags；`--help` 只显示帮助，不再运行包装命令。`portless clean` 会预览清理项并要求确认，自动化场景使用 `--yes`。`prune`、`clean`、`trust`、`hosts sync` 和服务安装会先检查 state 目录所有权与写权限，检查失败时不发送信号、不修改 hosts。

## 自定义 TLD 与 OAuth

- `--tld` 可接受 `dev.example.com` 这类多段小写 DNS 名，让本地 URL 使用 `https://myapp.dev.example.com`，适合复用生产同形的 OAuth redirect URI、跨子域 cookie 和 Host 路由。
- 只使用自己拥有并能配置的真实域名。严格 OAuth 服务通常不接受 `.localhost` 或 `.test` redirect URI；改用真实域名前，仍要在服务端登记精确 callback URL。
- 每个 DNS label 只能使用小写字母、数字和内部连字符，单个 label 最长 63 个字符，完整 TLD 和最终 hostname 各自不得超过 253 个字符，也不能带结尾点号。
- 同时配置重叠 TLD（例如 `example.com` 与 `dev.example.com`）时，Portless 按最长后缀匹配，避免把 `myapp.dev.example.com` 误拆到较短域名。
- 非 LAN 模式会把注册 hostname 同步到 `/etc/hosts` 并继续只绑定 loopback；多段自定义 TLD 不能与 LAN 模式组合，LAN 模式固定使用 `.local` 并忽略 `--tld`。
- 避免直接使用裸 `.com`、`.org` 等公共 TLD；避免 `.local` 的 mDNS 冲突，以及 `.dev`、`.app` 和其子域的 HSTS 约束。

## LAN 和真机联调

- 非 LAN 模式的代理和 HTTP redirect listener 只绑定 IPv4/IPv6 loopback：`127.0.0.1` 与 `::1`，不会通过 LAN、VPN 或其他网卡接受连接。
- `portless proxy start --lan` 会使用 mDNS，把服务暴露为 `<name>.local`，适合手机或同网段设备访问。
- 只有显式 LAN 模式会绑定 `0.0.0.0` 与 `::`；启用前要确认同网段暴露范围。
- LAN 模式会被 Portless 记住；如果要回到 `.localhost`，显式运行 `PORTLESS_LAN=0 portless proxy start` 或按当前项目脚本关闭 LAN 模式。
- macOS 自带 `dns-sd`；Linux 需要确认 `avahi-utils` 或等价 mDNS 工具可用。
- Next.js 使用 `.local` hostname 时，需要在 `next.config.js` 的 `allowedDevOrigins` 中加入对应域名，例如 `myapp.local` 和 `*.myapp.local`。

## Tailscale 和 Funnel

- Tailscale 分享前先确认 `tailscale` CLI 已安装并 `tailscale status` 可用。
- `--tailscale` 在 MagicDNS 开启时需要 Tailscale HTTPS 证书；MagicDNS 关闭时回退为节点 Tailscale IP 上的 HTTP。`portless list` 应能看到本地 URL 和 tailnet URL。
- `--tailscale-service[=<name>]` 把服务挂到 `https://<service>.<tailnet>`，不能与 `--funnel` 或 `--tailscale-port` 同用。
- `--funnel` 会公开暴露服务，还要求 tailnet 和当前节点都启用 Funnel；不要把它作为默认分享路径。
- 可以用 `PORTLESS_TAILSCALE=1` 或 `PORTLESS_FUNNEL=1` 设置默认行为，但只有在用户明确确认分享范围后才能写入项目或 shell 配置。

## 验收标准

- 能从 `portless list` 看到期望服务名和 URL。
- 浏览器或 Browser/Playwright 能打开稳定 URL，例如 `https://web.myapp.localhost`；一次性使用不要求写入项目配置。
- 原直接启动命令仍可作为回退路径，或 `PORTLESS=0 <原命令>` 可用。
- 项目脚本或 `portless.json` 改造后，必须证明原脚本、Portless 脚本和回退路径都可用。
- 多服务场景中，前端、API、WebSocket、OAuth callback、CORS 和 cookie origin 都指向稳定 hostname。
- HTTPS 的 HTTP/1.1 Upgrade 与 HTTP/2 extended CONNECT 都应保持 WebSocket/HMR 可用；依赖 Host 的后端应收到浏览器请求对应的 Host，而不是 loopback 地址。
- worktree 场景中不同工作区不会互相抢端口；必要时检查生成的子域名前缀。
- Safari 或系统 DNS 无法解析 `.localhost` 子域名时，运行 `portless hosts sync` 并记录清理方式 `portless hosts clean`。
- 如果需要同一组 app 同时支持多个本地域名后缀，可重复传 `--tld`，或用逗号分隔的 `PORTLESS_TLD`；记录主 URL 仍以第一个 TLD 为准，路由解析按最长后缀优先。

## 安全边界

- 不在 CI 中默认启动需要交互或提权的 Portless；CI 应使用直接端口或预先配置好的代理。
- 默认 HTTPS 首跑会生成并信任本地 CA；绑定 443/80 在 macOS/Linux 上可能触发 `sudo`；非交互环境、无 TTY 或 `CI=1` 下 Portless 会直接失败而不是提示。
- 提权代理仍应与发起用户共享 `~/.portless` 状态目录；不要把 route 写进 root 的 home。Windows/WSL 场景要同时验证 Linux 信任库与 Windows 当前用户 Root 信任库，并用 `portless clean` 对称清理。新生成的本地 CA 带 Name Constraints，只覆盖 `localhost`、`local` 和已配置 TLD。Linux 上 `portless trust` 还会写入调用用户的 Chrome/Chromium NSS 库。
- 不把 Portless 当线上入口或 QA 默认入口；它只解决本地开发、联调和分享。
- 涉及 sudo、信任本地 CA、`/etc/hosts`、OS startup service、Tailscale Funnel 时，先说明影响范围，并给出 `portless clean` 或对应卸载命令。
