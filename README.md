# Codex Model Guard · 模型守护

**macOS / Windows 上的 Codex 本地插件**　·　[下载 v1.2.0](https://github.com/ostwa1d/Codex-Model-Guard/releases/tag/v1.2.0)　·　[安装](#安装)　·　[题库与致谢](#题库与致谢)　·　[MIT](LICENSE)

用一张实时看板跟踪活跃对话的模型指纹。查看最像的模型、Sol 和 Astra 的家族概率，按对话查日志，选择仅记录异常或在下一个同步钩子暂停。深浅色跟随系统，适合常驻 Codex 侧栏。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dashboard-dark.png">
  <img src="docs/dashboard-light.png" alt="两条模拟对话的检测结果，分别展示最像的模型、家族概率、暂停与继续操作">
</picture>

*预览使用模拟数据。[深色预览](docs/dashboard-dark.png) · [浅色预览](docs/dashboard-light.png)*

> **先了解成本与边界**
>
> 每次主动检测会通过已登录的 Codex 发起 3 个临时分支请求，消耗账户额度。多个对话分别计算。分支可能携带所选对话的历史上下文，适用当前模型提供方的处理规则。只安装插件、打开看板或查询已有记录不会启动采样。
>
> 统计相似度不能验证真实后端。模型更新、系统提示、上下文和未收录模型都可能影响结果。重要工作建议先用「仅记录」观察。项目由社区独立维护。

## 题库与致谢

这些工具背后有一条清晰的研究和工程传承。感谢作者们把方法、样本和实现公开，让其他人能够检查结果并继续改进。

- **[hanlinwenyuan · hlwy-ai-checker](https://github.com/hanlinwenyuan/hlwy-ai-checker)** 早期用模型选择数字时的偏好检查渠道一致性，为这种检测方法提供了启发。
- **[xqy2006 · ModelTrace](https://github.com/xqy2006/ModelTrace)** 提供中英文采样题面的基础、参考指纹库与 v6 评分器。这里的模型概率来自这套方法。
- **[kiyoakii · is-gpt-nerfed](https://github.com/kiyoakii/is-gpt-nerfed)** 提供检测框架、判断逻辑和 Codex 客户端实现。
- **[tanis90 · codex-nerfed-win](https://github.com/tanis90/codex-nerfed-win)** 完成 Windows 移植。随包检测器在此基础上改编。
- **[rcell233 · llm-checker](https://github.com/rcell233/llm-checker)** 提供可对照的一键检测实现。

[查看第三方来源、改编范围、固定版本与完整许可](plugins/codex-model-guard/runtime/codex-nerfed-win/THIRD_PARTY_NOTICES.md) · [查看题面、评分器和指纹库校验值](plugins/codex-model-guard/runtime/codex-nerfed-win/bank/provenance.json)

## 日常使用

在 Codex 的本地对话里选择「模型守护」，或输入 `$codex-model-guard:guard-console`。可直接使用这些指令。

- 打开模型守护实时看板。
- 看一下有哪些对话已经暂停，哪些只是请求暂停。
- 按对话标题筛选最近十条检测记录，告诉我最近一次异常和恢复时间。

[打开实时看板](http://127.0.0.1:18427/) 可以调整全局及单个对话的处理策略、扫描间隔和暂停后复查间隔，手动重测、暂停或继续。查看状态和日志只读取已有结果，不另做指纹探测。

### 活跃对话

顶部的全局设置栏显示当前生效的异常处理策略和检测间隔。点击展开，修改后选择「应用设置」。收起不会丢弃本页尚未保存的修改，也不会让它们生效。

在「全部」「需关注」「进行中」「已停止」之间切换。「需关注」只显示进行中已暂停、暂停待确认、检测异常或等待重试的对话。每条对话只计一次；重新检测时暂不计入上次结果，已有暂停仍会显示。

对话状态和检测结果分列显示。Sol 与 Astra 的细条和数值分别表示各自的置信度，无有效样本时不显示百分比。右侧可重新检测，或按当前轮次状态暂停、撤回或继续。已停止的对话只提供重新检测。

点击对话名称可定位到对应日志。可按名称、模型或原因搜索，点击「清除筛选」返回全部记录。看板断线时保留上次同步的记录供查阅，禁用写操作并自动重连。「重新连接」只读取状态，不触发模型检测。

**如何理解「最像」**　这一行给出库内概率最高的单个模型。例如 GPT-6.3 Astra 为 60%，另一版 Astra 为 15%，家族总分就是 75%。当库外概率高于任何单个候选时，看板会分别显示「库外概率」与「库内最像」。无有效分数时不会用选定模型冒充检测结果。

### 状态怎么读

| 观察项 | 规则 |
| --- | --- |
| 对话列表 | 显示当前活跃的用户主对话，以及已停止且最后一次检测距今不足 1 小时的对话。过期后仍可查询保留的日志。 |
| 检测范围 | 只自动扫描选用 Sol 或 Astra 的活跃主对话。已停止的对话可手动重测，不会因此向原对话发消息。 |
| 指纹结果 | Sol 或 Astra 其中一个置信度达到 50% 就符合。两者都低于 50% 判异常。统计指纹无法证明后台模型的真实身份。 |
| 等待重试 | 缺少样本或检测失败时保留原暂停状态，活跃对话按 2、5、10 分钟退避重试，不超过当前配置间隔。 |
| 自动暂停 | 异常后按有效策略请求暂停。随后在支持的同步钩子处等待。只有收到等待确认才显示已暂停。自动暂停在复查符合后放行。 |
| 手动暂停 | 只影响当前轮次，需手动继续。手动操作不改变今后的异常处理策略。 |
| 时间 | 常规默认 30 分钟，暂停默认 10 分钟。调度器每分钟核对一次，到期才采样。排队、电脑休眠及采样耗时会影响实际时间。 |

## 从旧版升级

先运行 `.\Install.ps1` 更新插件，再运行 `.\Service.ps1 Update` 同步现有后台文件。更新程序只替换能识别的旧版文件，保留备份，检测中会跳过服务升级。更新时会重启正在运行的本机看板。浏览器中已有的旧版看板需要刷新。默认保留已信任的两个钩子定义和全部用户设置。

本机旧技能的守护路径继续使用 `~/.codex/skills/codex-model-guard/scripts`，其独立新版检测器放在 `~/.codex/model-guard/detector-v6`。原版独立技能的 Git 仓库不变。新部署的守护服务则使用 `~/.codex/model-guard/runtime` 中的配套文件。

## 题库与判断

本版对照 [codex-nerfed-win](https://github.com/tanis90/codex-nerfed-win)、[llm-checker](https://github.com/rcell233/llm-checker) 和 [ModelTrace](https://github.com/xqy2006/ModelTrace/tree/9dfc8ae9e6a162b5a7f27e088bf7db7e2ecca6ab) 的公开版本。采用 ModelTrace 2026 年 12 月 23 日的 23 模型指纹库与同版 v6 评分器。通过本机 Node.js 执行离线评分，输入只包含本次临时分支的回答与期望长度。版本、许可和 SHA-256 记录在 `bank/provenance.json`。

采样仍为每次三个临时分支，从四种中英文题面中不重复抽取三个，每次选 292 至 332 个 1 至 355 之间的整数。保留相同的任务分布，不混入未校准的推理题。对 Sol、Astra 两个家族分别汇总不同版本的全局概率。库外概率不会重新分摊到已知模型。只要有有效分数，两家族都低于 50% 就按异常处理，库外概率较高也可能触发自动暂停。无有效分数时保持原对话状态，活跃对话会重试。已停止的对话只允许手动重试。历史记录保留当时的分数和操作。

## macOS 版本

本仓库现在包含 macOS 运行层：使用 `launchd` 代替 Windows 任务计划程序，使用系统的 `python3`、`node` 和 `fcntl` 文件锁；插件查询、实时看板、定时扫描和 Codex hooks 的路径保持不变。

在 macOS 上，从仓库根目录执行：

```sh
./Install-mac.sh
./Service-mac.sh Status
```

首次启用会把运行文件部署到 `~/.codex/model-guard/runtime`，注册两个当前用户的 `~/Library/LaunchAgents` 任务，并合并 `PreModelRequest` 与 `PreToolUse` 钩子。请在 Codex 中检查并信任这两个钩子；安装程序不会代替你授予信任。停止、启动、更新或移除：

```sh
./Service-mac.sh Stop
./Service-mac.sh Start
./Service-mac.sh Update
./Service-mac.sh Remove
```

探测仍会通过 Codex 的临时分支消耗额度；只查看状态和日志不会触发探测。

## 安装

Windows 原版要求本机有已登录的 Codex、支持 `codex plugin` 命令的 CLI、Python 3.10 或更新版本（含 python.exe 与 pythonw.exe）、Windows 任务计划程序和 Node.js 20 或更高版本。macOS 版本需要已登录的 Codex CLI、Python 3.10+、Node.js 20+ 和可用的 launchd。优先使用 Codex 自带 Node.js，找不到时从 PATH 中查找 node.exe。已验证版本为 Codex CLI 0.177.4 和 Python 3.13。无需额外 Python 包。定时服务使用当前 Windows 用户默认的 `%USERPROFILE%\.codex`。

解压整个发行包，用 PowerShell 进入包含本说明的文件夹。先运行

```powershell
.\Install.ps1
.\Service.ps1 Status
```

安装程序校验清单内的文件，将本地插件源复制到 `~/.codex/model-guard/plugin-source`，通过 Codex CLI 添加该本地插件市场并安装插件。安装后可以移动解压目录。已打开的聊天如未显示入口，另开一个本地对话。若仍未显示，重启 Codex 后再查看已安装的插件。已配置过守护的电脑请按上方的升级步骤同步后台。请检查 Codex 中的钩子信任状态。

**新机器只有在决定启动自动检测后**才执行下列步骤。每次指纹采样约消耗 2–3 次短回答的额度，多个活跃对话分别计算。探测会经本机 Codex 调用模型，使用目标对话的临时分支。安装与查询不会主动触发采样。

```powershell
.\Service.ps1 Install
.\Service.ps1 Status
```

首次配置会将运行文件放入 `~/.codex/model-guard/runtime`，注册当前用户的扫描任务与看板任务，并合并两个钩子定义。检查 Codex 中的 PreModelRequest 和 PreToolUse，只在确认其指向本机上述运行目录内的 `guard.py hook` 后再授予信任。已有旧版会沿用 `~/.codex/skills/codex-model-guard/scripts`。插件不会替你批准钩子，也不在缓存内另注册一组钩子。

**暂停能力有限**。它依赖 Codex 执行下一次同步钩子，等待最多 6 小时。已发出的模型请求、执行中的命令和已输出的内容无法撤回。未信任、超时或没有下一个检查点时可能无法拦住后续输出。以已确认的状态为准。

## 维护与卸载

| PowerShell 命令 | 作用 |
| --- | --- |
| `.\Service.ps1 Status` | 查看任务、钩子与扫描状态，不发起探测 |
| `.\Service.ps1 Panel` | 启动已部署服务的本地看板 |
| `.\Service.ps1 Stop` | 关闭后台扫描并解除守护等待，保留看板与记录 |
| `.\Service.ps1 Start` | 重新启用已有的扫描任务 |
| `.\Uninstall.ps1` | 卸载插件和本地市场注册，保留后台服务、记录和本机源码 |
| `.\Service.ps1 Remove` | 单独停用守护并移除两项计划任务和对应的守护钩子定义，保留记录。也会影响原来安装的守护，仅在明确不再需要时执行 |

若要同时停用守护并卸载插件，先运行 `.\Service.ps1 Remove`，再运行 `.\Uninstall.ps1`。仅在插件管理中禁用或移除入口时，已有的后台监测仍会按原计划运行。

## 隐私与本机访问

- 看板只监听 `127.0.0.1:18427`。写操作检查来源和页面密钥。本机能访问该端口的其他进程也能获取看板内容，包括对话标题。请在可信的个人电脑上使用，不要将端口转发到外网。
- 主动采样请求创建临时、只读的分支，要求模型仅返回数字，并拒绝服务端发来的工具审批请求。请先了解提供方对历史上下文和费用的处理方式。评分在本机完成。定时检测沿用已配置的网络环境，不自动探测本机代理端口。
- 本地检测器会保存探测回答、会话标识、工作路径、模型和诊断记录。列表保留 1 小时仅指显示窗口，磁盘记录不会随之删除。卸载后仍保留本机记录。提交问题时请勿直接上传日志、数据库、控制密钥或个人对话截图。

## 实现与数据范围

本地插件市场为 `model-guard-local`，插件标识为 `codex-model-guard@model-guard-local`。

- `guard_status` 返回看板可达性、守护开关、上次调度、有效间隔与汇总数量。
- `guard_conversations` 通过可选的 `query` 按标题筛选，分别显示执行和检测状态，最多返回 100 行。
- `guard_log` 通过可选的 `query` 和 `limit` 筛选看板保留的近期记录，默认 10 条，最多 50 条，最新在前。
- 三个工具按需读取本机回环接口，无法改设置或触发重测，不读取面板控制密钥。调用明细工具会把相应对话标题与检测信息带入当前 Codex 对话。查询总览不返回标题。
- 本包没有附带用户的会话、原始采样结果、登录信息、设置或信任记录。运行时数据由本机保存在 `~/.codex/model-guard` 和 `~/.codex/nerfed-win`。
- 守护脚本和网页位于 `plugins/codex-model-guard/runtime/codex-model-guard/scripts`。运行目录和插件缓存分开。安装程序只自动替换可识别的旧版文件，遇到未识别的本地修改会停止。
- 本地市场结构参见 [OpenAI 插件打包文档](https://developers.openai.com/plugins/build/plugins)。项目在 GitHub 发布源码和 Windows 安装包，需通过本地市场安装。

## 离线验证

在本目录运行下列命令。测试使用模拟数据和临时回环端口，不发起模型请求。

```powershell
python.exe -I -B -X utf8 .\tests\test_quality.py -v
python.exe -I -B -X utf8 .\tests\test_plugin.py -v
python.exe -I -B -X utf8 .\plugins\codex-model-guard\runtime\codex-model-guard\scripts\test_panel.py -v
codex plugin list --marketplace model-guard-local --json
```

运行 `python.exe -I -B -X utf8 .\tests\review.py` 可依次执行 20 轮专题检查。另可运行 `python.exe -B -X utf8 .\tests\test_layout.py`，用已安装的 Playwright 和 Microsoft Edge 验证明暗模式、窄屏、宽屏及动态内容尺寸。日常使用看板无需安装 Playwright。

## 开发与分发

脚本、看板与离线测试都包含在仓库中。修改插件文件后，先暂存需要分发的文件，再运行 `python -I -B -X utf8 tests/update_manifest.py` 重建安装清单。用 `python -I -B -X utf8 tests/review.py` 做离线验证。可在临时 `CODEX_HOME` 下执行 `.\Service.ps1 Stage` 测试部署，这一步不会注册计划任务或钩子。清单校验用于检查文件一致性，不能证明下载来源可信。

本项目新增代码采用 [MIT 许可](LICENSE)。随包分发的各上游成果保留各自的版权与许可。重新打包时请保留 [第三方声明与许可文件](plugins/codex-model-guard/runtime/codex-nerfed-win/THIRD_PARTY_NOTICES.md)。提交新题库时请注明原始项目、作者、许可证、来源版本、改动和校准依据。
