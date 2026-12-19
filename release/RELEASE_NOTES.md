# CS2 Selfiestick v0.5.2

**适用版本**　Windows x64 · CS2 **1.42.0.2**（[Steam build 27459479](https://steamdb.info/patchnotes/27459479/)，ClientVersion 2000955）· [HLAE 2.193.2](https://github.com/advancedfx/advancedfx/releases/tag/v2.193.2)（AfxHookSource2 0.42.2）。

## 本次更新

- 适配 12 月 17 日发布的 CS2 更新。同步客户端和引擎的版本指纹，更新人物最终机位、渲染时钟和 Demo 文件读取位置。
- 保留 v0.5.0 正式版界面、人物防抖、越肩预设、道具出手回看和自动接续。自动模式仍在爆开后停留两秒 Demo 时间，锁定模式保持最终机位直到手动解除。
- 离线兼容性工具新增 `--hlae` 参数，可核对 x64 AfxHookSource2 的加载命令、客户端和引擎接口及六项共享特征码。

## 安装或升级

1. 在 Steam 更新 CS2。旧版 build 27215354 与本次发布的版本指纹不匹配。
2. 完整重启 HLAE 和 CS2，打开离线 Demo，选择一个语言版 DLL。原有 `selfiestick.ini` 可保留。
3. 在控制台执行 `mirv_loadlibrary "<DLL 的绝对路径>"`。按 **Ins** 打开面板，按 **F8** 启用或关闭镜头。

## 验证范围

已核对 Steam 公开版 Windows 文件、32 个 Schema 字段和 7 类特征码。27 个旧指纹或旧地址用例均按预期被拒绝，12 段防抖保护代码保持不变。中英文构建、人物和道具回归、1200 FPS 模拟时钟及界面残影测试通过。

**本次仅做后台离线验证。** 未在游戏内播放 Demo、测试 ReShade 共存或进行实际帧率录制。HLAE 2.193.2 的官方说明对应 CS2 1.42.0.1，本次核对的是自拍杆在 1.42.0.2 上所需的接口。详见[验证记录](https://github.com/Lyan-edit/CS2-selfiestick/blob/v0.5.2/docs/2026-12-19-v0.5.2-release-validation.md)。

## English

v0.5.2 targets **CS2 1.42.0.2 / build 27459479** with **HLAE 2.193.2 / AfxHookSource2 0.42.2** on Windows x64. It updates the client and engine fingerprints, final player view, render clock and demo-file lookup. The v0.5.0 UI, player stabilization and prop camera behavior are unchanged.

Update CS2 in Steam, restart HLAE and CS2, then load one language DLL in an offline demo. **Ins** opens the panel and **F8** toggles the camera. Both language builds passed offline tests. HLAE integration was checked statically. In-game playback, ReShade and real FPS capture remain untested on this build.

## 下载 / Downloads

| 文件 | 内容 |
| --- | --- |
| `Lyan_selfiestick-v0.5.2-zh-CN.dll` | 中文 DLL |
| `Lyan_selfiestick-v0.5.2-EN.dll` | English DLL |
| `Lyan_selfiestick-v0.5.2-CS2-27459479-HLAE-2.193.2-windows-x64.zip` | 双语 DLL、手册、默认配置和热键参考 |
| `Lyan_selfiestick-v0.5.2-source.zip` | 项目源码、许可证、构建及验证工具 |
| `SHA256SUMS.txt` | 上述四个附件的 SHA-256 |
