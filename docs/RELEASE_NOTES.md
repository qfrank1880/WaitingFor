# 回音处置预览版

- 同一对象防抖由 60 秒缩短为 2 秒，保留 250ms 按需查新与内存通知版本去重。
- 即时无焦点 Sea 浮条显示可自定义的处置键提示，5 秒隐藏，点击打开看板。
- 新增 F3 继续等、F4 标为已回；只处理最新一张已收到回复的待处置卡片。空队列零误操作，同人多卡不批量归档。
- 旧两键配置兼容，原内联面板支持四键；继续等不写事件，已回沿用 done。

业务源码改动文件：main.py、waitingfor/reply_watch.py、waitingfor/hotkey.py、waitingfor/board.py；另更新 README。新增运行依赖为 0。数据格式和来源跳转逻辑未改。

构建基线：Python 3.12.16、PySide6-Essentials 6.12.1、WinRT 3.2.1、PyInstaller 6.22.3。Windows x64 单文件绿色 EXE。

EXE SHA-256：
```text
14165B65C808C0FD5016B740E5B1918A5CDF5FEA2741E719641B955B853576E7
```

EXE 大小：41988976 字节。此值对应已交付构建，不承诺在另一台机器重新构建后逐字节相同。

发布前请先退出旧版托盘程序。当前仍为自测预览基线，真实 QQ/微信/浏览器端到端测试未由隔离测试替代。完整证据范围见 RELEASE_REPORT.md；许可证和最终 Release 标签待维护者确认。
