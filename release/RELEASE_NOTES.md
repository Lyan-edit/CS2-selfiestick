# CS2 Selfiestick v0.5.1

## 对应版本 / Runtime target

- **CS2：1.42.0.1 / Steam build 27045800**（2026-12-03 核对本机安装与 Steam 官方版本接口）。
- **HLAE：2.193.2 / AfxHookSource2 0.42.2**。
- Windows x64，中文／English 独立 DLL，正式版。

## 相比 v0.5.0 的更新

保留 **0.5.0 正式版 UI**、全部镜头功能和每帧算法；此前两轮 UI 重塑不纳入本次发布。

- 更新 client.dll、engine2.dll 精确版本指纹，继续拒绝未经验证的版本。
- 核验 32 个已用 Schema 字段和七类特征码，本次均无需改动。
- 重新定位人物 SetUpView 最终回调，核验完整重放、原生函数边界、栈对齐及最终机位历史写入。
- 更新 SetGlobals、Globals 存储／默认对象、绝对坐标 getter、脏变换重算、实体生命周期及 Demo file getter 的迁移地址。
- 保留人物身体机位、左右自拍、越肩预设、FOV 保持、Demo 渲染时钟与跨线程防抖；道具短寿命捕获、出手回看、固定距离、自动接续、爆开后 Demo 时间两秒停留、无限锁定和手动返回不变。
- 诊断标记更新为 `schema-probe-v45-prop-origin-cs2-27045800`。

## 验证

中英文 MSVC /MT DLL、隐藏生产 UI、Validation 与依赖检查通过。四项二进制兼容检查通过；18 个旧版本指纹／旧地址负例按预期拒绝，12 段 fix5 保护区保持原样。人物、道具、1200 FPS 时钟、同帧跨线程、持枪／切刀／FOV、暂停／跳转和 UI 残影回归通过。

**验证范围仅为后台、离线及隐藏进程检查；本轮没有启动或注入 CS2，没有新的实机 Demo、ReShade 共存或真实 FPS 录制。保留原防抖实现，不据此承诺剩余探员动画抽搐完全消除或零掉帧。自动地图碰撞避让尚未实现。**

## 升级

1. 完整退出并重新启动 HLAE／CS2，使用 HLAE 2.193.2。
2. 只加载一个语言 DLL：`mirv_loadlibrary "<DLL 的绝对路径>"`。
3. **Ins** 打开面板，**F8** 开关镜头，构建标识应为 **v0.5.1**。
4. 个人 INI 可保留。覆盖磁盘 DLL 不会更新已加载的旧模块；压缩包中的 INI 为干净默认配置。

## English

v0.5.1 targets **CS2 1.42.0.1 / build 27045800** and **HLAE 2.193.2 / AfxHookSource2 0.42.2**. The **v0.5.0 production UI** is retained; neither experimental UI redesign is included.

Exact PE guards and relocated final-view, render-clock, resolved-origin, lifecycle and demo-file addresses are updated. All 32 consumed schema fields and seven signature families remain valid. Existing player stabilization, body framing and prop behavior are preserved. Eighteen stale-version/address fixtures are rejected; the 12 protected stable sections remain unchanged.

Both language builds and native regressions pass. Validation is background-only, with no new live demo, game injection, ReShade or FPS capture test. Fully restart HLAE/CS2 and load one language DLL when upgrading.

## 附件 / Assets

- `Lyan_selfiestick-v0.5.1-zh-CN.dll` — 中文 DLL。
- `Lyan_selfiestick-v0.5.1-EN.dll` — English DLL.
- `Lyan_selfiestick-v0.5.1-CS2-27045800-HLAE-2.193.2-windows-x64.zip` — 两个语言 DLL、手册、默认配置及热键参考。
- `Lyan_selfiestick-v0.5.1-source.zip` — 完整源码、许可、构建与验证工具。
- `SHA256SUMS.txt` — 四个附件的 SHA-256。
