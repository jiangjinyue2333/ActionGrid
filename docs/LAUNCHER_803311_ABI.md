# 桌面 8.01.03.311 与 HyperOS 4.0.8 适配

2026-12-05 从设备 `10.10.10.34:5555` 读取实际安装的 `RELEASE-8.01.03.311-261102-11302004-R`（versionCode `801030311`）及桌面进程加载的系统库。系统为 Android 17 / API 37、`OS4.0.8.0.XPMCNXM`。适配版本为 ActionGrid `0.4.21`（37）。

## 样本与放行边界

- 桌面 APK SHA-256：`2bba16f6d6fedae09d7b769ee44cd5c4043f6d353a7bddbeefc6b7f3c2ac7a9c`。
- 桌面 ELF 指纹：`c78c1baf8f3f8553 / a7f731a99d8d7e53`，新增独立 `kCurrent803311`。
- 新 private 指纹：`1596eb368380005c / df0c6df9f5699a45`；新 AIDL：`c984eb488e22d70d / c8f9b74623951a78`；UI 仍为 `0447f0269df2c72f / 98e52e43a1f1887a`。只有这组三库与新桌面匹配时才启用已验证能力，不接受新旧系统库混配。
- public 指纹仍为 `e3cc5ece19a86f19 / 68095ade224bb05b`；public、UI 的样本差异仅在 Build ID，media 与旧样本逐字节相同。private 和 AIDL 有实际代码变化，不能归为 Build ID 刷新。
- Dart 指纹 `0a1d129e965ddd2a / 1c06d115b7d0036d` 仅作样本记录，不作为 Rust ABI 放行条件。新版 Flutter 没有启用 7748 专用语义恢复链。
- 数据库仍为 `/data/user_de/0/com.miui.home/databases/launcher4x7.db`，安装前稳定 DB/WAL 副本 `quick_check=ok`，包含 214 个 favorites、7 页，保持 4×7 网格和 4 个底栏位置。

## 原生入口与真实变化

地址为当前样本 RVA，运行时同时校验 ELF 指纹、系统配对和入口序言。

| 接口 | 803311 |
| --- | --- |
| FRB export / dispatcher | `0xa24d7c / 0x844a30` |
| 单项 / 批量 / 插入 / 删除操作号 | `851 / 875 / 847 / 838` |
| 小窗 / 分屏操作号 | `1054 / 809` |
| 工作区刷新 | `0x7f7de4` |
| ItemInfo / Vec 解码 | `0x9d1c80 / 0x9dc09c` |
| 网格列 / 行 | `0x705a54 / 0x705b00` |
| 触摸 | `0xdb7310` |
| 窗口焦点 / 按键 | `0x7a859c / 0x9df838` |
| 返回 / 重定向 / 返回识别 | `0x7636a4 / 0x6edadc / 0x742540` |

按键入口从 `(scene, event)` 改为 `(scene, UiDelegate, event)`，event 位于 x2。新 wrapper 在普通按键、文件夹首次返回及重复投递等所有转发路径保留三个原始参数，复用已有两级返回状态处理。触摸仍是 `(scene, event)`，焦点为 `(window, bool)`，返回回调为 `(helper)`，重定向为 `(bool)`。

返回识别的门控链仍是 `window data +0xb0 → Arc cell +0x10`；新版窗口 Arc 分配头与 data 指针的差值为 `0x10`。返回 helper 在新版窗口内的位置发生变化，但模块直接 hook 回调，没有按旧窗口偏移构造 helper 指针。

ItemInfo 保留 35 字段与 75 字节稀疏编码。小窗仍为 `String(package), String(activity), i32(taskId), i32(userId), bool(true)`；分屏为 `i32(taskId)`。实际窗口模式需单独验收。

真机还确认页码节点改为无空格的“第1页共7页”。共用解析器同时接受新旧格式，严格校验数字、完整后缀和页码范围，再更新状态；节点识别、跨页放置、焦点恢复和翻页事件复用这一入口。debug 探针同步识别新格式。

文件夹移入验收发现旧桌面节点可早于 workspace reload 完成返回：数据库已提交，但立即打开的文件夹仍显示旧成员。确认路径现在等待源图标从原桌面位置消失，再接受目标文件夹焦点；探针同样等待桌面移除源项后才打开文件夹，避免抢先操作旧视图。

分屏选择阶段还出现“Stash已清除”，但任务实际仍存活。`observeRecentSnapshot` 原来把稳定的卡片消失直接视作清除；现复用已有移除记录，要求关闭操作、观察到的向上滑动或无障碍清理全部与卡片消失同时成立。操作失败撤销对应记录，保留任务不播报清除，没有新增定时猜测或窗口切换黑名单。

系统四个实际 hook 为 createNode、providerPerformAction、findFocus、sendEvent；interaction/connection 的符号仅作存在性门控。interaction 实现大小发生变化，不能据入口存在声称函数整体不变。AIDL NodeInfo 构造器现在转调 Default，source/parent 等无效 ID 及 window 的初始值与旧版不同；现有虚拟节点构造显式设置 source、parent、window，正常路径不依赖旧的零初始值。

诊断接口从 launcher 的依赖库解析：ContentResolver 在 `libhyper_os_core_data_public.so`，Bundle 在 `libhyper_os_schema_public.so`，Runtime 在 `libhyper_os_app_public.so`。审计核对了实际调用约定、Result/Option/Bundle 的布局及字符串所有权；详细结果保存在 `artifacts/803311/system-audit/`。

## 离线检查与构建

| 检查 | 结果与证据 |
| --- | --- |
| 系统实际调用接口审计 | 170 个选定函数中 158 个归一化一致；四个 hook 调用约定与使用字段保持兼容，13 个诊断/字符串接口一致，差异逐项记录于 `system-audit/REPORT.md` |
| 桌面契约正例 | 803311、9239、8593、8565 实际 ELF 通过，报告在 `contract/`；没有 7748/8584 实际样本供本轮重跑，不把保留断言计作重新实测 |
| 契约反例 | 67/67 个篡改 ELF、错误 profile 或操作号被拒绝，`contract/negative-results.json` |
| PowerShell 系统配对矩阵 | 4 组正确配对通过、5 组旧新/混配被拒绝，`abi-matrix.json` |
| Java 单元测试 | app 57、hook 66，共 123 项，0 失败/错误 |
| 生产 C++ 回归 | 102 项通过，`native-grid-recents.log`；覆盖三参按键转发、两级/重复返回、页码解析/公告去重、旧文件夹树拒绝及任务清除的成功/失败/保留任务 |
| 构建与 Lint | Debug、未签名 Release 通过；Lint 0 错误、7 项既有警告，`gradle-build-recents.log` |
| 打包与工程 | 最终两种 APK ABI 检查、native policy、工程结构、`git diff --check` 通过；五类畸形 APK 拒绝检查通过 |

## 真机验收

证据路径以下均相对 `artifacts/803311/`。测试保留两个已启用的读屏服务与触摸探索，没有通过停用读屏获得成功结果。

| 操作 | 观察结果与证据 |
| --- | --- |
| 7 页翻页 | 带/不带托起均可识别紧凑页码，`page-*-fixed.txt`、`folderfix-page-2..7.txt`；日志的第 2–6 页为 28 项，第 7 页为 8 项，`runtime-pages.log` |
| 同页与跨页 | 文件管理/QQ 前后移动后还原，`same-page-restored/`；VVTTS 从第 6 页移至第 7 页再返回，`cross-moved/`、`cross-restored/` |
| 底栏 | 设置从底栏第 3 格移至第 7 页，再移回原位置，`dock-on-desktop/`、`dock-restored/` |
| 真实触摸 | 托起 Stash 后触摸真实图标、滑入空格、双击放置及逆向恢复，`touch-real-observed.txt`、`touch-empty-observed.txt`、`touch-doubletap-moved/`、`touch-restored/` |
| 已有文件夹 | 移入、前后排序、首次/第二次/快速返回及移出恢复；旧视图问题保留在 `folder-insert.txt`，修复后首次打开已包含 Stash，见 `folderfix-insert.txt`、`folderfix-extracted/` |
| 新文件夹 | Stash 与听吧创建临时文件夹 2626；依次移出成员、清理空夹并恢复位置，`newfolder-created/` 为 215 项，`newfolder-restored/` 恢复 214 项 |
| 小窗与分屏 | 最终包 Stash 的 task 3497 实际 `visible=true mode=freeform`；双任务分屏两项均为 `visible=true mode=multi-window`，见 `recentsfix-freeform-activity.txt`、`recentsfix-split-pair-activity.txt`；结束后恢复 fullscreen |
| 任务清除公告 | 最终包分屏/小窗观察窗口内无清除公告；关闭 Stash 后任务实际从 recents 消失并收到一条公告事件，`recentsfix-close.txt`、`recentsfix-close-tasks.txt`；事件文本为空，不能作为实际听到文字的证明 |
| 返回与取消 | 两轮返回键和退出最近任务可继续托起/取消；最终固定源图标焦点后，Home、Back、Recents 三路径取消均回到文件管理且无虚拟网格残留，`focus-recheck-results.json` |

### 焦点及验收限制

最初没有固定源焦点的两次 Home 往返中，取消后探针查到 TeamTalk。日志同时记录其他节点的连续焦点请求，而模块对文件管理 node 140 的恢复调用返回 success=1；这不足以归因给某个读屏或用户操作。明确定位源图标后重测，三种路径取消均恢复文件管理；直接从应用返回 Home/Back 的瞬间仍各有一次查询焦点为空，退出 Recents 则为文件管理。没有把这组结果描述为所有自动回焦稳定，也没有用重复抢焦点掩盖观察差异。

本机三键导航保持不变，全面屏边缘返回只有离线入口/状态验证，未实测手势。翻页与操作语音仅有事件或日志证据，未人工听测。清理全部仅作原生成功/失败回归，未在用户设备清空其他任务；旧记录中特殊标题任务、默认系统文件夹锚点、第三方应用兼容性未扩展验收。

小窗恢复第一次 `am start --windowingMode 1` 返回非零，但后续独立 dumpsys 已显示 fullscreen，保留于 `recentsfix-freeform-restore-first.txt`。最终重启后的第一次项目数检查误把底栏计入预期 32，探针实际只数桌面 28；修正预期后的 `final-restart-verified.txt` 通过。两者均不当作模块操作失败或隐藏的通过记录。

## 发布前真机验收与恢复

最终包 `ActionGrid-0.4.21-debug.apk` 为 5,008,037 字节，SHA-256 `f0471a33a3402758f3961e120ea5ccccd3733116b6b08beb82331c35362da332`。与原安装包使用同一 Debug 证书，覆盖安装证据为 `install-final.json`，已安装版本 0.4.21/37 见 `package-final.json`。最终只重启桌面，PID 9667 映射当前安装的 APK，设备 APK 哈希与交付文件一致，见 `home-maps-final.txt`、`final-verification.json`。

`diagnostics-final.log` 的当前 PID 确认 `module=0.4.21 profile=8.01.03.311 fingerprint=1 system=1 cap=0x5dff`，node/action/focus/motion/event 五项 hook 均为 1；最终 `lifted=0 slots=0 virtual_focus=-1 moving=0`，快照仍为 214 项、7 页。最后读取的 crash 缓冲只有先前日期记录，没有发现本次 PID 的新增崩溃；范围仅限实际读取的日志缓冲，`crash-final.json`。

`final-restored-after-recheck/layout.json` 与 `before/layout.json` 逐项一致（包含标题、容器、screen、坐标、尺寸和屏幕顺序），且数据库 `quick_check=ok`。保留基线原有的重叠坐标，没有顺手整理。`settings-after.json` 与基线一致；`preferences-comparison.json` 显示桌面偏好和更新偏好不变，诊断偏好只有 `native_contact_time` 更新。全程未用备份覆盖实时数据库，未重启整机。

以上安装包哈希和真机证据对应发布前的 Debug 验收包。正式包由 `v0.4.21` 标签触发仓库工作流重新构建，使用现有发布证书签名并验证；对外更新日志为 `docs/RELEASE_0.4.21.md`，正式包与在线更新清单以该版本 Release 附件为准。

## 复现

样本保存在忽略目录 `tmp/device-803311-20261205/`，构建与真机证据位于 `artifacts/803311/`。使用已安装 NDK `28.2.13676358`；构建过程的 `JAVA_HOME` 指向本机已安装的 Microsoft JDK 21.0.13，没有修改机器环境设置。

```powershell
$sample = 'tmp/device-803311-20261205'
$ndk = 'C:/Users/liqia/AppData/Local/Android/Sdk/ndk/28.2.13676358'
python scripts/verify-launcher-contract.py "$sample/com.miui.home/native/libapp_launcher.so" --profile 803311 --llvm-nm "$ndk/toolchains/llvm/prebuilt/windows-x86_64/bin/llvm-nm.exe" --json
./scripts/verify-native-abi.ps1 -PrivateLibrary "$sample/system/libhyper_os_accessibility_private.dylib.so" -PublicLibrary "$sample/system/libhyper_os_accessibility_public.so" -LauncherLibrary "$sample/com.miui.home/native/libapp_launcher.so" -DartLibrary "$sample/com.miui.home/native/libapp.so" -AidlLibrary "$sample/system/libhyper_os_aidl.dylib.so" -UiLibrary "$sample/system/libhyper_os_ui_public.so"
./scripts/test-native-policy.ps1 -NdkDirectory $ndk
./scripts/test-native-grid.ps1 -Serial '10.10.10.34:5555' -NdkDirectory $ndk
```
