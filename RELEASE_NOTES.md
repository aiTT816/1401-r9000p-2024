# 1401 一键版 · 联想拯救者 R9000P 2024 / macOS 26 Tahoe

完整单文件包 `1401-oneclick-R9000P2024.zip`（不分卷），官方 v3.4.1 完整程序 + 优化引擎 overlay，
含一键预检、EFI 一键拷贝与傻瓜安装手册。SHA256 见 `SHA256SUMS.txt`。

- 修复 #238 / #236 / #228 / #242；#231 仅源码、未进包内 Mac App
- MT7922 网卡、ALC287 声卡（含睡眠唤醒扬声器 EAPD 补丁）、防卡顿守卫
- **recipe `untested`，未真机验证，不保证一次进桌面**
- 独立 SSD 安装，备份 + BitLocker 恢复密钥先存，绝不抹 Windows 盘
- 上游 [nullmoth/1401](https://github.com/nullmoth/1401)，PolyForm Noncommercial 1.0.0
