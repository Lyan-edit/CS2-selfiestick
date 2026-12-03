# 2026-12-01：恢复 0.5.0 正式 UI 与当前版本兼容性检查

结论：**两轮 UI 重塑已停用，已恢复 v0.5.0 正式版 UI；v0.5.0 尚不适配本机当前 CS2。** 本次是恢复和检查，没有改写游戏兼容地址，也没有发布新的 GitHub 版本。

## 恢复内容

- 以 Git 标签 `v0.5.0` / commit `c71fff1f58fff2b54314d974caf9363f3fd10538` 为基线，12 个被 UI 重塑改动的受跟踪文件均已恢复为标签原始内容，包括主源码、项目、构建／打包脚本、默认设置和说明。
- 两轮 UI 新增的实现、双语运行时切换、磨砂卡片、设置页和相关测试文件已移出活动源码，保存在回退检查点。使用正式版原有中／英文独立构建方式。
- `bin/selfiestick_hlae.dll` 已恢复为原始中文正式 DLL，SHA-256：`D224503C33759B0BE98DD7B7422C6443A74AF47D8D672E4C5C466358E7015813`，1,191,936 字节，与正式发布包一致。英文正式 DLL 保持原始文件。
- 未覆盖个人 INI、日志或运动诊断。保留既有机位算法、防抖和道具逻辑，12 段 fix5 保护区校验通过。
- 回退前完整工作区备份：`dist/checkpoints/2026-12-01-before-ui-rollback/two-ui-redesigns-working-tree.zip`，SHA-256：`02c59ad51490373ec592ccbb4c04d5fe71f20f7af132a14382b9de424dcb51fc`。新增文件与活动编译输出另外移至同检查点的 `retired-ui-files` / `retired-builds`。

## 本机版本

| 项目 | v0.5.0 原适配目标 | 当前核对结果 |
| --- | --- | --- |
| CS2 PatchVersion | 1.42.0.0 | **1.42.0.1** |
| Steam build | 26798866 | **27045800** |
| HLAE | 2.193.1 | **2.193.2** |
| AfxHookSource2 | 0.42.1 | **0.42.2** |

游戏版本来自安装目录 `game/csgo/steam.inf` 和 `steamapps/appmanifest_730.acf`。当前 steam.inf 记录 VersionDate `Nov 30 2026`、SourceRevision `11288028`。HLAE 来自工作区 `hlae_2_193_2/HLAE.exe` 文件版本 `2.193.2.0` 及包内更新记录，并核对官方 latest 发行信息。HLAE 包位于工作区；没有读取正在运行进程的加载模块，不能据此断言正在运行的游戏已经加载此 HLAE。

官方 [HLAE v2.193.2](https://github.com/advancedfx/advancedfx/releases/tag/v2.193.2) 包含 AfxHookSource2 0.42.2，并注明适配 CS2 1.42.0.1。[v2.193.1…v2.193.2 源码比较](https://github.com/advancedfx/advancedfx/compare/v2.193.1...v2.193.2) 共 3 个提交；`AfxHookSource2/main.cpp`、`MirvTime.cpp` 未变化，addresses.cpp 的变化是死亡提示生命周期签名。未发现本轮 HLAE 改动引入新的相机串接格式变化；这不等同于旧自拍杆已兼容新游戏。

## 确定的不兼容项

- client PE 指纹：旧 `6AFF8722 / 0298E000 / 0255893D` → 当前 `6B04B843 / 02996000 / 0256AA7C`。
- engine2 PE 指纹：旧 `6AFF86F1 / 00A0A000 / 0072375E` → 当前 `6B04A8DD / 00A0A000 / 0071DB8C`。
- 独立只读检查中，client/schema 兼容性检查、人物最终回调、人物渲染时钟和道具 Demo 时钟四项检查均失败。32 个已用 Schema 字段仍相同，7 类基础 pattern 的匹配数量仍为 `1 / 1 / 2 / 1 / 1 / 1 / 1`，因此不能仅凭“特征码能找到”认定适配。
- 实体 Add/Remove 主虚表与函数地址发生迁移；旧绝对坐标 getter 不再通过 dirty-transform 指令校验。
- 旧人物最终回调地址处的 20 字节指令已不匹配；Globals 存储和 Demo getter 地址也已改变。

只读 PE/RTTI/函数边界分析发现下列迁移，**仅为后续适配定位记录，尚未应用或做运行时验证**：

| 位置 | v0.5.0 地址 | 当前观察地址 |
| --- | --- | --- |
| 原生视角函数范围 | B92A20…B9315C | B97500…B97C3C |
| 早期 SetUpView 标记 | B92D0E | B977EE |
| 最终回调重放候选 | B930F0 | B97BD0 |
| SetGlobals[11] | B76760 | B7B240 |
| Globals storage / default | 2223AD0 / 2223B80 | 222AAD0 / 222AB80 |
| EntitySystem vtable | 1C290A0 | 1C2F0E0 |
| 实体 Add[15] / Remove[16] | 9F2F60 / 9F39E0 | 9F73C0 / 9F7E40 |
| Demo file[69] | 743F0 | 743B0 |
| Demo tick[3] / pause[12] | 35970 / 35930 | 35970 / 35930 |

当前代码的精确版本保护会拒绝未经核验的初始化／相关调用。本次保留全部保护，没有通过只修改指纹或关闭保护强行加载旧地址。**恢复 UI 不会恢复新游戏的兼容性；当前组合仍需要单独适配。**

## 后台验证

- PowerShell 7 / MSVC 重新编译原正式版中文 UiPreview、英文 UiPreview 和 Validation，全部成功。UiPreview 直接包含原生产源码及原 Win32/GDI 后端，隐藏窗口从未显示。
- 两语言完整离线人物／道具／稳定性回归均通过；原生兼容门验证通过；正式 DLL 依赖检查通过。
- 原 ImGui 样式、人物／道具／运行状态渲染及滑轨反复调整后的全帧残影比较通过，实际图片已检查。
- 对新安装 client/schema 使用 `SEC_IMAGE_NO_EXECUTE` 的生产扫描器检查通过，仅证明基础 pattern 可读、可匹配；不覆盖固定地址的兼容性。
- 检查未启动、注入或前台操作 CS2，没有实机 Demo、ReShade 共存或 FPS 录制验证。离线回归通过不代表通过了上述新游戏兼容性检查。

详细输出保存在 `dist/compatibility-check-2026-12-01/`，包含四项兼容性检查日志、`observed-binaries.json`、中英文离线回归及编译记录。
