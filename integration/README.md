# 吊装模块的本地开发与交付

在 Windows 仓库根目录运行下列命令。准备 Python 3.12 或更新版本，安装 `python -m pip install -e ".[desktop,dev]"`。在 frontend 目录按锁文件运行 `pnpm install --frozen-lockfile`。构建需要 Git、Node.js、Edge，其他 Chromium 浏览器可用环境变量 `LIFTCALC_BROWSER` 指定可执行文件。开发解释器优先取 `LIFTCALC_DEV_PY`，其次尝试本仓库、同级 liftcalc 目录中带 pytest 和 packaging 的虚拟环境，最后使用 PATH 的 python。

| 入口 | 行为 |
| --- | --- |
| 01_运行开发版.cmd | 类型检查，构建并启动桌面工作台 |
| 02_运行回归测试.cmd | pytest 全量、桌面和嵌入构建、集成包复算和浏览器检查 |
| 03_生成集成模块.cmd | 将当前工作树中的已跟踪内核、最新页面、按数据源重建的 SQLite 和接口定义打成 release 下的 ZIP |
| 04_同步至综合验算系统.cmd | 生成并安装模块。传入 `--archive` 可复用已验证的 ZIP |
| 05_生成独立安装包.cmd | 重建独立界面，调用原 packaging/build_portable.bat 重建免安装目录。原脚本使用 LIFTCALC_BASE_PY |
| 06_一键发布.cmd | 通过 02 的全部检查后，有指定目标才会同步。不会向 GitHub 上传 |
| 07_回退模块.cmd | 复验并切换至上一版本，再次执行可以切回来 |

## 更新与回退

同步和回退需要已存在的宿主根目录。可通过 `--target` 或环境变量 `LIFTCALC_TARGET` 提供。若目标下有 runtime/venv/Scripts/python.exe，使用它做安装检查，否则使用开发解释器。目标环境在其他位置时请传 `--python`。模块包依赖见包内 requirements.txt，更新过程不会自动安装或升级宿主依赖。

以下 PowerShell 示例只写入仓库的 out 目录和 release 目录。

```powershell
$hostDir = New-Item -ItemType Directory -Force .\out\local-host
.\06_一键发布.cmd --target $hostDir.FullName
.\integration\run.cmd verify --archive (Get-ChildItem release\*.zip | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
# 另一次更新成功后才有上一版本
.\07_回退模块.cmd --target $hostDir.FullName
```

- 宿主只新增 modules/liftcalc 子目录。同步过程加目录锁、解包、检查全部文件的 SHA-256、复算五类算例并运行无头页面检查。失败时保留原指针。异常断电留下 .sync-lock 时，先确认没有同步进程再清理空锁目录。
- versions 下以清单的 SHA-256 为目录名，active.json 记录 active 与 previous。通过同卷替换切换指针。重复安装同一版本会保留回退记录。运行中的项目应固定使用打开时选定的同一版本。旧目录保留，避免影响已打开的项目。
- 只安装来自可信构建的包。哈希能检查内容是否变化，不能认证发布者。检查会执行包内 Python 和 JavaScript。正式交付前核对 manifest.json 的 revision、dirty、versions 和文件清单，使用 dirty 为 false 的提交构建。
- release 包使用仓库内置算例。单机直接吊、单机吊梁、双机直接抬吊、双机独立吊梁、双机共用平衡梁分别与 tests/reference_results.json 比对。双机直接抬吊样例特意保留两台起重机负荷率超限的结果。计划搜索成功与工程校核通过是两个判断。变更计算规则时需独立复核后更新基准和 CHANGELOG.md。回退按对应版本封存的 regression.json 校验。

## 宿主接口

宿主先读取 active.json，按 active 选定一个完整的 versions 子目录。接入方需实现以下适配，安装模块本身不会改写宿主的菜单、页面和现有计算逻辑。

1. 加载该目录的 ui/hoist-panel.js。给容器指定高度，调用 `const dispose = window.mountHoist(element, api)` 挂载，离开页面调用 `dispose()`。公开类型见 contracts/host.ts、types.ts。嵌入版默认空表，样式限定在 Shadow DOM。
2. 对接 models、calculate、report、export，按需提供 cad。可在同一 Python 进程使用 `liftcalc.api.LiftApi`，也可用独立进程 `python -I -B -X utf8 worker.py --local <缓存目录>`。用标准输入输出传递一条 UTF-8 JSON 消息，进程非零退出时读取标准错误。独立进程下宿主须记录本次输入与结果图纸 ID、序号的对应关系。每个工程使用独立私有缓存，跨进程导出可直接读取本次计算快照。
3. 项目读写使用 `window.LiftcalcProject.open(project)` 和 `window.LiftcalcProject.save(draft)`。通过 initial 传入草稿、changed 收到编辑状态、ready 取得 state、home 和 calculate 控制器。格式 liftcalc-project 第 1 版保存 editor 草稿或 case 计算输入，二者取其一。草稿允许未填完，计算需完整输入。支持旧 cosco-hoist-1 和原始算例，未知版本拒绝打开。详见 contracts/project.schema.json。

| worker 请求 | 返回 |
| --- | --- |
| `{"action":"version"}` | 内核、机型数据、接口和工程格式版本 |
| `{"action":"models"}` | 取 models 数组传给前端 |
| migrate、validate、calculate 加 case 字段 | 依次用于迁移、输入检查、执行计算 |
| export 加原 case、format 和可选的 index | 省略序号生成 HTML 或 DOCX，零起始序号导出 SVG、PNG、DXF。返回 name 和 Base64 编码的 content |

在仓库中也可以用 `python -I -B -X utf8 integration/active.py <宿主目录> --panel` 查找当前页面路径，或把 --panel 换成缓存目录并从标准输入传入请求。此命令每次读取最新指针，跨多个请求的会话应固定调用同一版本的 worker.py。
