# liftcalc · 本地吊装校核与双机抬吊上轨

[本地开发、模块打包、同步与回退](integration/README.md) · [工程格式](contracts/project.schema.json) · [版本记录](CHANGELOG.md)

`liftcalc` 是一套在 Windows 本地离线运行的吊装计算工作台。它按原厂起重性能表校核单机吊装，也能按选定吊点与重心计算双机分载、搜索两台起重机的站位与水平转运轨迹，并输出图纸、HTML 和 Word 计算书。

- **单机模式**：给定吊重和工作幅度，反查最远可用幅度、校核负荷率与起升高度；吊物四吊点按真实几何计算索力和所需钩高。
- **双机模式**：按吊点 A/B 与重心 G 做静力分载，搜索固定站位和水平转运路径，对全程幅度、负荷率、占地与净距做连续区间校核，并标出超限或待核区间。
- **共用内核**　独立工作台和宿主嵌入页面复用 Vue 组件，桌面与模块共用 Python 计算接口，保留 Typer 命令行。
- **出图**：统一图元模型 → SVG / PNG / DXF；计算书支持 HTML 预览和 Word 导出。前端构建产物随仓库提供，安装后可离线使用。

> 想快速改某个功能？直接跳到 [文件地图](#文件地图按功能定位)，那里逐文件列出了职责和关键函数。

[快速开始](#快速开始) · [功能说明](#功能说明) · [文件地图](#文件地图按功能定位) · [数据流](#数据流) · [数据与机型](#数据与机型) · [算例验证](#算例验证) · [命令行](#命令行) · [测试与复验](#测试与复验) · [维护提示](#维护提示与已知边界) · [文档索引](#文档索引)

---

## 快速开始

需要 **Python 3.12+** 的 Windows 电脑。在仓库根目录打开 PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[desktop]"
.\启动单机工作台.cmd
```

以后双击 `启动单机工作台.cmd` 即可。首次安装需联网，之后界面、车型数据和 DXF 查看器全部离线可用。窗口默认最大化，右上角切换浅色/深色；默认 pywebview + WebView2，原生窗口启动失败时回退 Edge/Chrome 独立窗口。异常写入 `%TEMP%\liftcalc-error.log`。

首页的「工程署名」可填写本次工程名称和设计人。单机、双机图纸的标题栏和计算书会采用这些信息。

生成结果后，点击「计算书预览」即可阅读本次校核正文和附图。可从预览窗口导出自包含的 HTML 或保存可编辑的 Word 文档。双机未生成可用轨迹时，计算书保留输入条件和搜索记录中的阻碍。

命令行只需 `pip install -e .`（不含桌面依赖），见 [命令行](#命令行)。

---

## 功能说明

### 单机吊装

1. **吊物与重心**：输入质量、长宽高、重心坐标和吊点内缩；输入页显示吊物水平时的布置，计算后按所选吊挂方式绘制悬吊姿态。
2. **机型与工况**：按标称最大起重量排序选车，再选起重性能表工况及实际安装的主吊钩组。
3. **计算与出图**：指定工作幅度，或反查满足条件的最大表列幅度；结果显示采用的额载、负荷率、所需钩高和表列起升高度。

计算总起重量 = 吊物质量 + 吊钩组质量 +（吊梁质量 + 其他吊索具质量）× 索具动载系数。直吊时吊梁质量为零。幅度介于两列之间时按**同一工况和臂长内较大的表列幅度**校核，不插值、不外推。所需钩高按最低角点离地高度加该点至钩心的竖向高差计算。

新建单机直吊默认采用**等长吊索**。四吊点在同一平面上对称布置，可填统一索长或水平姿态参考钩高，也可按最大索间夹角估算。自由悬吊时，吊物和吊索一起转动，直至钩心和重心位于同一铅垂线上。程序按该姿态计算投影包络、纵横高差、索力及钩高。名义索力按重力线与吊点平面的交点双线性分配。四索静力不定，静力上下限按各索单独求取，不能把四个上限当成同时发生的荷载。实际姿态和张力需结合吊索刚度、制造偏差及试吊结果复核。旧工程未设置 `load.equal_legs` 时保留原水平调平算法。

单机以钩心处各上索两两之间的最大空间夹角为判据，项目限值 60°，超过即不通过。分索表另列各索与竖直方向的夹角。几何估算按水平距离最远的上索与水平面成 60° 取上索竖向高度，使用吊梁时再加顶面至吊梁吊点的高度。

使用**吊梁**时，先选框架梁、大扁担梁或小扁担梁，再选表面挂点或托底。框架梁用四根等长上索和四根垂直下索。三种梁均可选择纵向（梁长沿吊物长度 X 轴）或横向（梁长沿吊物宽度 Y 轴），小扁担梁可选单根或双根独立使用。切换方向时，预设尺寸随方向调整，手填梁尺寸及已打开工程的梁尺寸保留。表面挂点位置不变，按新方向重新编号，托底带位置按新轴向重新预设。单根扁担梁每端下挂孔各接两根独立下索，程序同时核对共孔下索夹角。表面挂点按实物坐标填写，原点为吊物形心。侧面挂点需复核下索净距。托底按矩形包络的两道吊带估算，不含端部余量。

各索单独编号，按吊物和每根梁分别列静力平衡方程，名义力取可行解各顶点的平均值。双根小扁担梁按两梁等重、各梁重心在上下挂点中间计算。四点同高并关于重心对称时，可估算两梁上下挂点的投影间距。若当前姿态无法平衡，保留布置图并列出原因。梁体、挂孔、连接件、稳定性及实际挂法需另核。未指定新梁型的旧工程仍按原吊梁模型计算。

#### 吊梁分段选配

在单机吊第 1 步选择吊梁，点击 **梁与货物** 或 **吊钩与梁** 切换。两段可按任意顺序填写，独立选择索具。预检区显示单根几何索长、夹角及待调整项。下段选取 T1～T4 和托底带，上段选取 U 系列。切换分段保留已选参数。

- 直接填写梁底至货物上表面的净高，梁底按梁下挂点平面计。也可用 T1 长度反算，单根扁担可按下索与竖直方向夹角不超过 30° 估算后填入。侧面挂点的高差另计，四根下索按各自端点计算。
- 框架梁长度和宽度可分别填写，也可按四个挂点相对重心的最大偏距填入最小覆盖尺寸，向上取整至毫米。横向时长度沿 Y 轴、宽度沿 X 轴。覆盖尺寸仅供选型，须按实际吊梁复核。
- 新建扁担梁按四个挂点沿梁长方向相对重心的平均绝对偏距对称布置梁下连接点，最远到梁端。计算跨度需与实梁核对。旧工程保留原有位置，可手动转为自动布置。双机梁中心至吊物顶面的高度在吊梁参数中填写，沿用原图示基准。
- 上段高度指梁上吊点到吊钩中心的竖向距离。可输入高度、用单根上索长反算、按 60° 估算，或沿用顶面或底面至钩心的总高。顶面至钩心总高等于下段高度、上下挂点高差及上段高度之和。
- 双根小扁担自动间距会联算上下段，须提供梁重和吊物质量并满足对称条件。分段预检仅作几何参考，整机计算仍须校核受力平衡、角度、净距及额定能力。旧版吊梁布置保留原测量基准。

分段几何测试可用 Node.js 24 执行 `node --test frontend/tests/beamSegments.test.mjs`。

#### 索具库与选配

单机和双机共用同一索具库。点击任一组的 **选配**，先选整组或单个索号，再从库选择或手动填写。手填参数默认只随工程保存，勾选 **同时存入索具库** 可复用。参数窗口内的自重和 SWL 均按单件填写。

在 **索具选配 → 管理索具库** 中填写名称及规格、单件自重（kg）和对应挂法的安全工作载荷 SWL（t）。可新增、修改、删除，按组选择或逐件替换。桌面版把库保存在当前用户的 `%LOCALAPPDATA%\liftcalc\rigging-library.json`，工程另存所选参数，改库后需重新选取才会更新工程。

单机每个编号计一件。直吊索为 S，上索为 U，下索为 T，托底带为 B。选库后，下一步只补填未选索具和附件总质量，吊梁另计。未选库时可手填索具总质量。结果和计算书按各索静拉力上限与 SWL 对照，超限列明编号。静拉力未计索具自重、动载和挂法折减，托底带内力、防滑与局部承压需另核。

#### 单机图纸与附加复核

| 图号 | 内容 | 生成条件 |
| --- | --- | --- |
| S-01 | 整车立面、吊物包络、幅度及高度尺寸链 | 有可绘制的起重机工况 |
| S-02 | 主视、端视、俯视及吊物受力轴测图，逐索核对长度、分力和静力范围 | 提供吊物参数 |
| S-03 | 吊梁受力、吊点布置和上索明细 | 使用吊梁 |
| S-04 | 四支腿布置、反力和垫板平均压力 | 输入工况反力、垫板尺寸、有效承压面积及允许压力 |

在机型页展开“支腿与地基复核（选填）”。地基平均压力按输入的支腿反力除以有效承压面积计算。结果不能代替地基稳定性、吊梁强度、产品适配及全过程三维净空复核。

图纸下拉框切换当前页，点击图纸放大。SVG、DXF 和 PNG 按当前页导出，“整套 ZIP”打包全部图纸。HTML 与 Word 使用同一份计算结果和附图。接口保留单机的 `id` 和 `svg`，另以 `drawings` 返回逐张标识、图号和预览。整套与计算书导出使用计算结果标识。

单机的“回转中心至车尾距离”选填，单位 m。软件按品牌、机型和工况从[车尾尺寸资料](src/liftcalc/data/pack/crane/rear_offsets.csv)自动带入已核实的值，缺少资料时留空。可以按实车修改。清空、填 0 或负数均关闭间距标注。更换机型时重新带入该机型的默认值。手填值只用于本次工程。

立面图的 d 为回转中心至吊物近边的投影距离减去下车尾距。双机各端视图按起吊时吊物短边方向投影，仅用已核实的原厂尺寸。图示间距不参与起重能力、站位和路径校核。详见[逐款核对记录和原厂图纸页码](docs/handover/车尾尺寸核对.md)。

图纸支持导出 DXF / SVG / PNG，计算书可在预览窗口导出自包含 HTML 或可编辑 Word 文档；CAD 查看器可只读打开本次 DXF 或 32 MB 以内的本地 DXF。

### 双机抬吊上轨

| 步骤 | 操作与结果 |
|---|---|
| 1 · 吊物、吊点与重心 | 选择双机独立吊梁、直接抬吊或共用平衡梁，输入实际吊点和重心 G，预览分载 |
| 2–3 · A/B 机工况 | 各选机型，工况自动或手动；按全程幅度与负荷率选固定臂长；填钩组、索具、含支腿的占地包络 |
| 4 · 转运与场地 | 起吊与落位姿态、圆形障碍、水平净距、轨距；可自动搜索站位或锁定实测站位再搜轨迹 |
| 5 · 图纸与校核 | 查看工况、臂长、分载、幅度上界、负荷率、全程最小净距下界；超限/待核按轨迹区间显示，可点击定位回放 |

直接抬吊按水平刚体和两根竖向吊索求静力平衡。重心投影 P 落在 A、B 连线之间时，A 侧比例为 `PB/AB`，B 侧为 `AP/AB`。每台机计算总起重量 =（本机分担吊物质量 + 本侧索具质量）× 载荷放大系数 + 本机钩组质量。校核覆盖承载、幅度、水平位置（占地、障碍、吊臂水平投影净距）。起升高度及起升、下放过程需另行校核。默认负荷率上限单机 90%、双机每台 80%，属项目判定参数。

#### 双机索具选配

第 1 步按吊装方式显示索具分组。直吊索为 SA、SB。梁上单肢为 UA、UB，双肢为 UA1、UA2 和 UB1、UB2。梁下 T1～T4 对应 P1～P4。调整配对时，下索跟随货物吊点。各机工况页也可直接修改本侧上索或直吊索。

- 为某下吊点选配后，原填该点质量暂时停用，附件可在 **下索及附件** 中补填。下索总质量按实际位置计入合成重心和分载。
- 每台机选配上索或直吊索后，其原填索具总质量暂时停用。该机未选件及附件质量在工况页补填。清除本侧全部选配后恢复原总质量。计算输入中的 `cranes[].rigging` 和 `beam.lower_rigging` 为逐件 `transfer.gear` 之外的质量，单位 t。
- 选配后按单件对照 SWL，超限列入全程不通过项，缺规格列为待核。下索取梁端拉力，共用梁按各索静力上限分别核对。上索及直吊索静拉力忽略本索自重。动载、实际挂法和附件强度须另核。

#### 双机独立吊梁（默认）

[双机独立吊梁示例](cases/rail-transfer-independent.json)采用两根互不连接的横梁。P1 至 P4 为车辆指定的四处吊点，局部 XYZ 从吊物形心量取。长侧面预设按 A 梁连接 P1、P2，B 梁连接 P3、P4。可切换配对，使用前须核对车辆和吊具图纸。

1. 每梁中心位于配对两点的水平中点，正向由首点指向次点。梁的上吊点、重心可沿梁轴偏移。单吊耳按竖直悬吊考虑。对称双肢上索用两耳的中点确定吊钩投影，按耳距和夹角画图，本模式夹角上限取 60°。
2. 按吊物、两梁和下索具的合成重心对两个吊钩投影分载。逐梁按下吊点间距取矩求两根下索的梁端反力，扣除各自下索具自重求吊物端反力。要求所有下索受拉。每根梁分别比较梁下计算载荷与该布置的额定值。上索具质量计入各机总起重量，上索单肢静拉力忽略上索自重。
3. 两梁按各自的长、宽和朝向进行水平净距检查。吊物与两根梁保持水平且同步转运。梁与吊耳强度、车辆局部承载、索具选型、实际调平与不同步影响需单独复核。图示高度不参与起重机选型。
4. 算例使用 `transfer.beam.bars` 提供两根梁，`pins` 为从 1 开始的吊点编号。程序推算吊钩投影 UA、UB，无需填写 `transfer.lugs`。轨迹图和回放跟踪吊钩投影，端视图仅显示本机吊梁和下索。

#### 双机共用平衡梁

第一步选择“双机共用平衡梁”，可参考[两上四下示例](cases/rail-transfer-beam.json)。梁上 UA、UB 分别连接两台起重机，梁下四根索竖直连接货物 P1 至 P4。所有坐标从吊物形心量取，梁框长宽方向与货物平行。可选长侧面、端面或顶面预设，四个销孔中心 XYZ 均可独立修改。侧面吊点需按实物外伸，避免下索夹持吊物。梁框需覆盖各连接点。

1. 货物重心投影须在四点围成的区域内部。按竖向力、双轴力矩平衡和各索受力非负求每根下索的静力可行范围。单根实际索力须结合刚度、索长及调平核实。
2. 按吊物、梁自重和四组下索具质量及各自位置求水平合成重心，须落在 UA 与 UB 连线内部。两机静载按合成重心到对侧上吊点的距离占上吊点间距的比例分担。默认让 UA、UB 的 Y 坐标随合成重心对齐，可改为实梁坐标。
3. 每机计算总起重量 =（本机分担静载 + 本机梁上索具质量）× 载荷放大系数 + 本机钩组质量。梁下计算载荷 =（吊物质量 + 四组下索具质量）× 载荷放大系数，与当前布置的梁下额定载荷比较。未填额定载荷或侧吊未填附件半径时标为待核。
4. 站位、轨迹、幅度及回放均跟踪 UA、UB。梁框与吊物同步运动，分别检查与两机占地包络、场地障碍的水平净距。竖向高度只用于示意。附独立平衡梁受力图。

示例数据仅用于演示。两机同步和水平姿态属于计算假定，实际布置许可、梁体及连接强度、稳定性、不同步引起的载荷变化和三维净距需单独复核。

图纸包含同比例第一角法静力三视图、带轨道与站位的转运平面图，以及 A/B 机各自的 P0 起吊端视图。

---

## 文件地图（按功能定位）

行数为静态统计，供规模参考。所有 `__init__.py`（13 个）均为空的包标记，**不可删除**，否则 import 失败。

### 入口与编排 · `src/liftcalc/`

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `dusk.py` | 767 | 桌面宿主。`DesktopApi`/`BrowserApi`、`main()`；pywebview 原生窗口与 Bottle 本地 HTTP 两套宿主共用 `dusk_static`；`LIFTCALC_UI=auto/app/browser/native`。图纸按 token 取，导出走 `render()`/`export()` |
| `__init__.py` | 10 | 版本常量 `__version__`、`ENGINE_NAME` |

**`cli/`** — 命令行

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `cli/main.py` | 369 | Typer 全部命令：`calc`、`report`、`draw`、`capability`、`render`、`schema`、`compare`、`selftest`，以及 `data build/validate/crane-template/crane-validate`。`_emit_result()` 定义退出码映射 |

**`services/`** — 计算编排

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `services/calc.py` | 1360 | **总入口**。case 校验、单位换算、分发到 8 类计算、汇总结果。`parse_case()`、`run_case()`、`run_many()`、`_capability_case()`、`_eye_case()` 等 |
| `services/cases.py` | 364 | 全部 case 的 Pydantic 契约与注册表 `CASE_MODELS`（8 种），`Units`、`CapabilityCase` 等 |
| `services/compare.py` | 150 | 与原程序结果对拍，按 verdict 一致性与偏差分 BLOCKING/HIGH/WARN/PASS，输出 Markdown |

**`core/`** — 通用原语

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `core/units.py` | 72 | pint 单位边界：`UREG`、`Q`、`to_quantity()`、`UnitError` |
| `core/result.py` | 76 | 结果契约：`Verdict`、`CheckResult`、`ComputationResult.summarize()` |
| `core/errors.py` | 76 | 错误码层级（2xxx 输入 / 3xxx 数据 / 4xxx 定义域 / 5xxx 内部），`to_dict()` |
| `core/formula.py` | 81 | 公式登记：`Formula`、`load_formulas()`、`get_formulas()`；计算书据 ID 取公式与来源 |
| `core/version.py` | 34 | `engine_version()`、`canonical_json()`、`digest()`、`data_version_of()` |
| `core/tolerance.py` | 43 | 三档容差、`rel_diff()`、`close()`、`oracle_grade()` |
| `core/format.py` | 19 | `sig()`（其余 `fixed`/`ratio_text` 无调用方） |

### 计算内核

**`crane/`** — 起重机校核与转运（核心）

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `crane/capability.py` | 174 | 单机/双机能力反查。`required_load()`、`find_capability()`、`assess_single()`、`find_dual()`、`split_by_ratio()`；上限 90%/80%，跨档向上取档 |
| `crane/select.py` | 190 | 正算选型。`lookup_capacity()`、`load_ratio()`、`check_working_region()`、`outrigger_reactions()`、`ground_pressure()`；副臂折减、第五支腿规则 |
| `crane/transfer.py` | 967 | 双机转运核心。`Transfer.shares()` 分载、`StationGeometry`、`candidate_stations()`、`candidate_routes()`、`assess_route()` 连续区间校核、`plan_transfer()` 总调度、`improve_clearance()` |
| `crane/transfer_search.py` | 245 | 网格搜索与净距提升。`lattice_routes()` 优先队列 minimax 搜索、`improve_clearance()` 分层图 DP |

**`lifting/`** — 吊物、索具与构件

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `lifting/load_geometry.py` | 290 | 四索几何与受力、所需起升高度、双机分载。`sling_report()`、`required_lift_height()`、`dual_split()`、`fallback_split()` |
| `lifting/eye.py` | 245 | 吊耳 5 项校核（承压、净截面、端部剪切、焊缝、销轴双剪与抗弯）。`check_eye()` |
| `lifting/beam.py` | 230 | 吊梁 4 种闭式工况（简支/悬臂 × 均布/集中）。`check_beam()`；`required_inertia_for_deflection()` 暂无调用方且有量纲问题 |
| `lifting/rigging.py` | 188 | 钢丝绳破断力、多分支受力、卸扣/吊钩选型。`check_rigging()`、`rope_break_force()`、`select_from_table()` |

**`sections/`** — 截面特性

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `sections/models.py` | 95 | `SectionProps`、`RawIntegrals` 数据模型 |
| `sections/props.py` | 185 | 多边形格林公式积分、主轴与模量。`raw_integrals()`、`make_section()`、`section_from_polygons()` |
| `sections/custom.py` | 128 | 参数化截面（矩形、箱、管、工字、槽、T、角），含扭转常数近似 |
| `sections/steel.py` | 148 | 型钢表值优先、否则按轮廓积分；`get_section()`、`composite()` |
| `sections/outline.py` | 91 | 各截面轮廓坐标，计算与绘图共用；`i_section()`、`channel()` 等 |

**`geometry/`** — 形体与重心

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `geometry/solids.py` | 135 | 规则立体的解析体积与形心。`box()`、`cylinder()`、`spherical_cap()`、`elbow()`、`torus()` |
| `geometry/centroid.py` | 78 | 组合体重心。`assembly_centroid()`（生产调用）、`mass_centroid()`（无调用方） |
| `geometry/revolve.py` | 42 | Pappus 回转体。`pappus_volume()`、`pappus_surface()`（后者无调用方） |

**`fea/`** 与 **`codecheck/`** — 杆系与限值

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `fea/frame2d.py` | 212 | 2D 平面杆系有限元（每节点 3 自由度，水平梁单元）。`solve_frame()`、`internal_force_at()` |
| `codecheck/limits.py` | 52 | 材料设计限值唯一来源：`Limit`、`tensile_design_strength()` 等，**全部为占位系数待核定** |
| `codecheck/steel_gb.py` | 70 | 长细比与允许应力。`slenderness()`、`check_slenderness()`；生产路径未接入 |

### 数据层 · `data/`

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `data/importer.py` | 258 | 从 `data/pack` CSV 重建 SQLite 数据库。`build_db()`、`_config_counterweight()` |
| `data/crane_table.py` | 263 | 性能表读取与校验。`load_capacity_csv()`、`validate_capacity()`、`write_template()`；幅度递增、额定不增、不超吨级、跨页来源放行 |
| `data/repo.py` | 126 | 只读仓储，`mode=ro` 连接。`model_capacity()`、`capacity()`、`main_hooks()`、`meta()` |
| `data/validate.py` | 96 | 建库后数据完整性校验。`validate_db()` |
| `data/schema.sql` | — | SQLite 表结构（DDL） |

### 出图与报告

**`drawing/`** — 图元、图面与三端渲染

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `drawing/primitives.py` | 206 | **图元 IR**：`Line`/`Circle`/`Polyline`/`Text`/`Image`/`Figure`、`Text.bbox()`、`text_width()`；单位 mm、y 向上，文字 `(x,y)` 为锚点且 y 是字框顶边 |
| `drawing/figures.py` | 1037 | 单机立面与能力表。`elevation_figure()`、`capability_figure()`、`eye_figure()`、`section_figure()`、`figures_for()`；A3 自动选比例与版面 |
| `drawing/transfer.py` | 431 | 双机图纸。`sheets()` 产 4 张图、`statics()` 三视图、`trajectory()` 平面图、`crane_elevation()` 端视图 |
| `drawing/body.py` | 177 | 矢量车身。`draw_truck()`、`drawing_axles()` 读机型真实轴数；轴距仍为示意 |
| `drawing/dim.py` | 329 | 尺寸链与引线。`h_dim()`、`v_dim()`、`aligned_dim()`、`angle_dim()`、`leader()` |
| `drawing/annotation.py` | 117 | 文字避让与辅助线断口。`place_label()`、`clear_annotation_lines()` |
| `drawing/sheet.py` | 272 | 图框/分区/标题栏/性能表/说明。`Sheet`、`draw_frame()`、`title_block()`、`perf_table()` |
| `drawing/style.py` | 110 | 三端样式唯一来源：图层、颜色、线宽、图幅、比例梯 |
| `drawing/svg.py` | 88 | SVG 渲染 `to_svg()`；y 翻转、`Image` 内嵌 base64 |
| `drawing/png.py` | 155 | PNG 渲染 `to_png()`；PIL 自绘，字体候选链 `LIFTCALC_FONT → msyh → simhei → Noto → DejaVu` |
| `drawing/dxf.py` | 76 | DXF 渲染 `to_dxf()`；ezdxf R2010，仅线/圆/折线/文字，**不处理 Image 图元** |
| `drawing/load3d.py` | 253 | 吊物三维轴测示意 `load_figure()`；数据取自 `result.aux["load"]`，不重算 |

**`report/`**

| 文件 | 行数 | 职责 / 关键入口 |
|---|---:|---|
| `report/render.py` | 548 | Word 计算书 `render_report()`；结构：1 依据 → 2 参数 → 3 过程（含吊物与重心、逐臂扫描）→ 4 汇总 → 5 结论 → 7 提示 → 附录 A |

### 前端 · `frontend/`

构建产物在 `src/liftcalc/dusk_static/`，由 Vite 打包，**提交源码改动时需一并重建**。

| 文件 | 行数 | 职责 |
|---|---:|---|
| `frontend/src/App.vue` | 439 | 主壳与单机工作台：模式路由、单机表单、结果页的图纸/CAD/3D 标签、导出 |
| `frontend/src/TransferPane.vue` | 290 | 双机抬吊上轨 5 步向导，分载预估、站位预览 |
| `frontend/src/TransferResults.vue` | 249 | 转运结果：连续问题区间合并、峰值指标、图纸排序、点击定位回放、DXF 导出 |
| `frontend/src/TransferPlot.vue` | 159 | SVG 平面图：机身姿态、足迹、障碍、轨距、轨迹与动画 `seek()/play()/place()` |
| `frontend/src/CadPane.vue` | 122 | MLightCAD 只读 DXF 查看，可开本次或本地 ≤32 MB 文件 |
| `frontend/src/SheetViewer.vue` | 84 | 图纸模态放大，滚轮缩放与拖拽平移 |
| `frontend/src/Load3D.vue` | 160 | 纯 SVG 轴测示意（非真实 3D） |
| `frontend/src/ModeHome.vue` | 49 | 首页两张模式卡片 |
| `frontend/src/NumberEntry.vue` | 19 | 数值输入封装与校验提示 |
| `frontend/src/RiggingHeight.vue` | 46 | 钩—吊物竖向距离输入（顶部/底部基准或几何估算） |
| `frontend/src/types.ts` | 113 | 全部全局类型与 `Window.pywebview` 声明，契约中心 |
| `frontend/src/craneModels.ts` | 21 | 机型分组与按吨位排序 |
| `frontend/src/riggingHeight.ts` | 7 | 索高基准换算 `riggingRise()` |
| `frontend/src/main.ts` | 4 | 应用挂载 |
| `frontend/src/dusk.css` | — | 全局样式 |
| `frontend/{index.html,vite.config.ts,tsconfig.json,package.json,pnpm-lock.yaml,pnpm-workspace.yaml}` | — | 构建配置 |

### 工具脚本 · `tools/`

均为维护/一次性用途，不参与软件运行。

| 文件 | 行数 | 职责 |
|---|---:|---|
| `tools/extract_pdf_table.py` | 105 | 用 pymupdf `find_tables` 从规格书 PDF 直读性能表，已在 XCT130L8_1 验证 |
| `tools/stitch_tiles.py` | 66 | PDF 页切图并把幅度标签拼到各臂长列左侧 |
| `tools/dxf_preview.py` | 195 | 用 ezdxf + PIL 渲染 DXF（含 INSERT 块变换与 `\U+XXXX` 汉字），无 CAD 时验收用 |
| `tools/render_png.py` | 30 | 结果 JSON → PNG 批量出图入口 |
| `tools/sheet_from_template.py` | 97 | 改造原版 DXF 模板出图的试验（未完成待办） |
| `tools/md2docx.py` | 182 | 说明书 Markdown → Word（供不写代码的审阅人） |
| `tools/transcribe_qy70k1.py` | 193 | QY70K-1 性能表转录与四道自检 |
| `tools/transcribe_qy100h3.py` | 130 | QY100H-3 转录（kg→t） |
| `tools/transcribe_qy130h1.py` | 96 | QY130H-1 配重 30 t 表转录 |
| `tools/transcribe_qy130h1_t2.py` | 95 | QY130H-1 配重 20 t 表转录与交叉验证 |
| `tools/transcribe_qay200.py` | 110 | QAY200 转录与自检 |

> 原 `tools/qay300_data.py`（废弃残表）和 `tools/update_doc_42.py`（一次性文档替换）已清理；清理前的完整版本保存在 git 提交 `4706e9d`。

### 测试 · `tests/`

21 个文件约 3356 行，覆盖内核、数据、图纸、CLI 与工程对照。按用途定位：

- **单机能力**：`test_capability.py`（载荷组成/最远幅度/双机 80%）、`test_capability_boundaries.py`（跨档/配置/主钩）、`test_capability_case.py`（case 契约与出图）、`test_crane_table.py`、`test_data.py`
- **吊物与结构**：`test_load_geometry.py`（四索/偏心/钩高/分载）、`test_eye.py`、`test_structures.py`（梁/索具/支腿/FEA）、`test_sections.py`、`test_property.py`、`test_geometry.py`
- **双机转运**：`test_rail_transfer.py`（516 行，最全：避障/斜穿/净距/超载证据/无计划原因）
- **图纸与宿主**：`test_drawing.py`（尺寸链/版面/三端渲染）、`test_drawing_axles.py`、`test_boom_connections.py`、`test_dusk.py`
- **接口与回归**：`test_cli.py`、`test_compare.py`、`test_imports.py`（分层约束）、`test_offline.py`、`test_reference_lifts.py`（公开工程算例）

---

## 数据流

![liftcalc 架构总览](docs/架构图.png)

上图按运行时路径排列：入口 → 宿主 → 编排 → 内核 → 只读数据 → 成果，每个节点下方标了对应文件。可交互版本见 [docs/架构图.html](docs/架构图.html)，可切换明暗主题、点选节点看职责，并导出 PNG/SVG。为避免连线交叉，图上只画一条到 Repo 的读边；转运规划同样经 Repo 取两机性能表。

| 层 | 主要入口 | 职责与接口 |
|---|---|---|
| 工作台界面 | [App.vue](frontend/src/App.vue)、[TransferPane.vue](frontend/src/TransferPane.vue) | 收集单机或双机输入，维持工况步骤和计算快照。[craneModels.ts](frontend/src/craneModels.ts) 按品牌和机型分组并按标称吨位排列。[TransferResults.vue](frontend/src/TransferResults.vue) 归并连续的问题区间，[TransferPlot.vue](frontend/src/TransferPlot.vue) 显示平面位姿并定位回放。 |
| 桌面宿主 | [dusk.py](src/liftcalc/dusk.py) | `DesktopApi` 提供机型列表、计算及图纸导出。原生窗口经 pywebview 调用。浏览器回退模式由 Bottle 本地服务承载同一套页面，`BrowserApi` 复用计算逻辑。接口为图纸分配导出标识，预览和导出使用同一份图元。 |
| CLI 与服务层 | [cli/main.py](src/liftcalc/cli/main.py)、[services/cases.py](src/liftcalc/services/cases.py)、[services/calc.py](src/liftcalc/services/calc.py) | CLI 读取 JSON 或 YAML 工况，`run_case` 按工况类型校验并调度。输出结构由 [core/result.py](src/liftcalc/core/result.py) 定义，其中 `CheckResult` 记录单项判定、代入值、单位及数据来源，`ComputationResult` 汇总校核项、警告和出图数据。 |
| 计算内核 | [crane/](src/liftcalc/crane)、[lifting/](src/liftcalc/lifting)、[geometry/](src/liftcalc/geometry) | 起重性能表校核、吊物及索力、吊耳、吊梁与几何计算。[sections/](src/liftcalc/sections)、[fea/](src/liftcalc/fea) 和 [codecheck/](src/liftcalc/codecheck) 分别处理截面、平面杆系和构件校核。 |
| 数据层 | [data/importer.py](src/liftcalc/data/importer.py)、[schema.sql](src/liftcalc/data/schema.sql)、[data/repo.py](src/liftcalc/data/repo.py) | 从 CSV 建 SQLite 库。只读 `Repo` 按品牌、机型、工况和臂长查询离散表值，另向界面提供标称吨位、主吊钩组及各臂长的最大表列额定总起重量。 |
| 图纸与计算书 | [drawing/](src/liftcalc/drawing)、[report/content.py](src/liftcalc/report/content.py)、[report/render.py](src/liftcalc/report/render.py) | SVG、PNG 和 DXF 共用图元及标注位置。计算书从单机或双机校核快照组织正文、判据和证据，再将同一份内容输出为可预览的 HTML 和可编辑的 DOCX。 |

**单机链路**：桌面/CLI 输入 → `run_case` 解析吊物几何 → `lifting/load_geometry.py` 与 `lifting/suspension.py` 求悬吊姿态、索力与钩高 → `crane/capability.py` 逐工况核对钩组、负荷率、起升高度资料 → `lifting/review.py` 复核选填项目 → `ComputationResult` → `drawing/rigging.py` 组织图纸与计算书附图。

**双机链路**：`crane/transfer.py` 的 `Transfer` 校验输入、`shares()` 求分载 → `plan_transfer()` 比较直线/转向/格网候选路径 → `assess_route()` 对插值轨迹算幅度包络与净距下界、选一组真实表贯穿全程并逐段核对 → 按证据等级择优、`improve_clearance()` 提升净距 → 返回站位、位姿、区间与证据给前端回放。

**出图链路**：`result.aux` → 图元构造函数（`figures`/`transfer`/`body`/`dim`/`sheet`/`load3d`）→ `Figure.primitives` → `svg`/`png`/`dxf` 按类型分派并从 `style.py` 取样式。

---

## 数据与机型

桌面端使用随仓库的 CSV 数据包，CLI 默认读 `data/liftcalc.sqlite` 快照。收录 **27 款机型、730 组配置、11285 个额载格点**，涵盖徐工、三一、中联汽车吊及徐工 QAY200/QAY300 全地面起重机，标称吨位 25–300 t。查表按实车配重、支腿状态、伸缩组合、作业方位及主钩组选工况；每个格点带原厂表页码。

数据源在 `src/liftcalc/data/pack/crane/`：`models.csv`（机型元数据：自重、轴数、支腿跨距、主/副钩重、吨级）、`main_hooks.csv`（多钩机型逐钩记录）、`<型号>.capacity.csv`（逐格点：臂长、幅度、额载、仰角、钩高、倍率、来源页、config）。`config` 列区分同臂长的不同工况（配重、伸缩组合），不填即唯一工况。

录入校验见 `data/crane_table.py`：幅度递增、额定不增、不超吨级、首末仰角与表头一致、钩高单调；不过则 `data build` 拒绝建库。部分原表小幅度段额定回增经核对为真实值，CSV 的 `note` 已标注并在校验中按警告处理。

查表前仍须按实车核对钩重、额定能力、倍率、配重位置与作业方位。`models.csv` 的 `metadata_note` 列记录公告状态、变型差异等口径。

---

## 算例验证

| 验证对象 | 输入与可复算的结果 |
|---|---|
| 单机跨幅度档 | 三一 STC1100T7，38.5 t 全配重，侧后方，总吊重 34 t。10.00 m 时臂长 36.7 m、额载 39 t，负荷率 **87.18%**；10.01 m 取 12 m 档，额载降至 32.3 t，触发超限 |
| 双机转向中段超载 | 两机对称吊 50 t，B 机总吊重 28.565 t、臂长 36.7 m。起止幅度 9.883 m 负荷率 **73.24%**，中途 10.100 m 升至 **89.27%**，检出中段超过 80% 限值 |
| 偏心四吊点 | ITI 图 3：总重 8000 lbf、吊点纵距 10 ft、重心距端 3 ft。竖向反力范围 A/B 各 **1600–4000 lbf**，C/D 各 **0–2400 lbf** |

武汉体育中心钢桁架双机设计负荷率复算 **85.798%**（论文 85.8%）。另有盾构翻身、工业模块回转及现场分载对照，见 [cases/README.md](cases/README.md) 与 `tests/test_reference_lifts.py`。

双机演示算例：`cases/rail-transfer-demo.json`、`rail-transfer-auto-stagger.json`、`rail-transfer-oblique.json`、`rail-transfer-1m-clearance.json`、`rail-transfer-rotation-check.json`。

---

## 命令行

在仓库根目录运行，默认读 `data/liftcalc.sqlite`：

```powershell
.\liftcalc.ps1 capability --model QY70K-1 --config "主臂25.98m" --target-radius 10 --required-height 6 --payload 10 --hook 0.616 --rigging 0.3 --out out\cap.json
.\liftcalc.ps1 report --in out\cap.json --out out\吊装计算书.docx
.\liftcalc.ps1 draw --in out\cap.json --out out\cap.dxf --format dxf
```

上例总吊重 10.946 t，表点额载 15.5 t、钩高 24.43 m、负荷率 70.62%；`draw` 会生成多份 DXF，`cap-2.dxf` 为立面图。省略 `--target-radius` 可反查最远幅度。`capability --mode dual` 提供静态分载与双机幅度反查；连续轨迹用桌面首页。更多参数见 `.\liftcalc.ps1 capability --help`。

**退出码**：0 满足；1 判定 FAIL（或对拍阻断/高偏差）；2 输入或参数错误；3 数据库/基础数据错误；4 超出定义域；5 内部或启动错误；6 `capability` 资料不足。三种计算结论在传 `--out` 时均写入 JSON。

重建数据库：

```powershell
.\liftcalc.ps1 data build --pack src/liftcalc/data/pack --out data/liftcalc.sqlite
.\liftcalc.ps1 data validate --db data/liftcalc.sqlite
```

---

## 测试与复验

```powershell
# 安装含测试依赖并运行全部回归
.\.venv\Scripts\python.exe -m pip install -e ".[desktop,dev]"
.\.venv\Scripts\python.exe -m pytest

# 变更前端后重建打包产物
Push-Location frontend
pnpm install --frozen-lockfile
pnpm run build
Pop-Location
```

提交 Vue 源码改动时须一并提交重建后的 `src/liftcalc/dusk_static`。离线约束由 `tests/test_offline.py` 保证；分层约束（内核不依赖外部、report 不调计算内核）由 `tests/test_imports.py` 保证。

---

## 维护提示与已知边界

以下是静态通读确认的注意点，改动前先看对应文件：

1. **核对项**：`crane/capability.py` 跨档后高度判定用精确浮点比较；`cli/main.py` 的 NA 分支读 `aux['capability']['explanation']`，双机分支未写该键；`data/repo.py` 的 `material()` 未按板厚筛选就取首行；`drawing/dxf.py` 不处理 `Image` 图元；`report/render.py` 章节号跳过 6。
2. **待核定假设**：`codecheck/limits.py` 全部限值为占位系数；负荷率上限 90%/80%、双机不同步系数、四索静力线分配、动载系数作用范围（现为 `吊件 + 吊钩 + 索具×系数`）均需专家确认。
3. **模型近似**：吊物水平 + 线分配是静力近似，倾斜与调平由现场倒链解决；支腿反力为理想刚体模型；截面表值路径对非对称型钢假定形心居中；平面杆系仅支持水平梁单元。
4. **搜索边界**：双机搜索范围与格网精度有限，适用于水平悬空转运复核；`transfer.py` 含若干硬编码阈值与段数预算，超长轨迹会被拒绝。
5. **未接入生产路径的函数**：`beam.required_inertia_for_deflection`（且均布分支量纲有误）、`geometry.revolve.pappus_surface`、`geometry.centroid.mass_centroid`、`fea.frame2d.internal_force_at`、`steel_gb` 的三个 `*_allowable`、`core` 中若干格式化与容差函数。保留供测试/后续使用，改动时别误以为在运行中生效。
6. **`out/` 是忽略目录**，内含历次 CLI 产物（`out/bz/` 的原厂 PDF 与 `out/交付/` 的计算书/图纸），按需自行清理，程序不依赖它。
7. **原程序背景**：原程序 `吊装助理 v1.1.3.8` 加壳混淆，算法无法反编译；本项目的计算逻辑按规范重建并与原程序对拍得到。原程序图纸资源（DXF/DWG/图片）已有部分随仓库附带于 `docs/handover/`。原程序配置文件含供应商数据库凭据，不得访问或外传。

---

## 文档索引

- [交接文档](docs/handover/交接文档.md) / [.docx](docs/handover/交接文档.docx)：绘图系统现状、数据录入、踩过的坑与验收清单（部分状态描述早于本 README，以本文件和代码为准）
- [算例与原始资料](cases/README.md)
- [代码地图](#文件地图按功能定位)：本文件上文，逐文件定位
- [pyproject.toml](pyproject.toml)：依赖、脚本入口、mypy/ruff 配置
