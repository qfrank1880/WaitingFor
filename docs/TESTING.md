# 验证说明

在 Windows 的项目根目录按 README 执行 `python -B -X utf8 tests/run_checks.py`。脚本创建私有桌面并给子进程设置临时 LOCALAPPDATA，模拟通知、OCR 分支和来源窗口；不访问真实等待记录。原始输出写到 tests/*.log，受 .gitignore 排除。不要手动删去通知隔离后端来运行这些测试。

共 99 项 unittest：监听/解析/Gate/容错 53、来源跳转 17、无焦点浮条 9、回音处置 20；还有 125%/150% 截图、日期规则、录入/清空/OCR/预览、四键设置和 Sea 界面脚本。私有桌面合成窗口测试不能替代 QQ/微信/浏览器实机验收，也不能证明所有硬件加速窗口的 PrintWindow 内容都正确。

`tests/check_plan_a_exe.py <EXE路径>` 验证实际 EXE：托盘、单实例、四键注册/释放、空待处置 F3/F4 无操作、呼出/收起、正常退出和空库完整性。它运行原生通知接口初始化，但没有产生真实聊天通知。

真机顺序：退出旧版→启动本版→录入并回车确认测试对象→确认 QQ 总通知/通知中心开而原横幅关→让对方发新消息→检查无声不抢焦点浮条→F3 后立即发下一条新消息→F4 仅归档最新待处置一张→空队列再次 F4 无操作。浮条自动隐藏后也测试按键。另在 QQ/微信/浏览器分别验证来源跳转、双击编辑和图片预览。

以下探针不会自动启动，也不是产品运行依赖：

```powershell
# 只读权限/快照数量，再试订阅；在 tools/ 写无正文 JSON
.\.venv\Scripts\python.exe tools/check_native_access.py
# 人工采集至多十分钟，每五秒一次；Ctrl+C 退出
.\.venv\Scripts\python.exe tools/probe_notification_versions.py
```

后一个探针只写五列元数据：读取时刻、快照总数、通知ID、创建时间戳、版本变化类型。正文与 BLAKE2b 摘要仅留内存，CSV 无应用、联系人、标题或正文。它读取系统通知但不请求权限、不订阅事件、不改设置；产物受 .gitignore 排除。不要将其本机输出不经检查上传。
