#!/bin/bash
# 1401 一键拷 EFI 到内置 macOS 盘 (R9000P 2024)
# 用法: 在 macOS 桌面打开 1401 U 盘, 双击本文件。不要改名, 不要用文本编辑器打开保存。
# 它只做四件事: 自动认盘 -> 备份 -> 拷贝 BOOT+OC -> 校验后卸载。
# 认盘原理: 目标 = 当前 macOS 所在物理盘的 EFI 分区。Windows 盘上没有正在运行的
# macOS, 所以结构上认不到 Windows 盘; 挂载后若发现 Microsoft 文件夹还会立刻停下。
set -u

DESKTOP_DIR="${EFI_DESKTOP_DIR:-$HOME/Desktop}"
BACKUP_ROOT="$DESKTOP_DIR/EFI备份-勿删"
LOG="$DESKTOP_DIR/EFI拷贝日志.txt"
STAMP="$(date +%Y%m%d-%H%M%S)"
MOUNT_DIR=""
TARGET_ESP=""

say() { printf '%s\n' "$*"; printf '%s %s\n' "$(date '+%F %T')" "$*" >>"$LOG" 2>/dev/null || true; }
pause_exit() {
  local code="$1"
  echo
  if [ "$code" -eq 0 ]; then
    echo "=================================================="
    echo "  成功。下一步照做:"
    echo "  1. 正常关机 (苹果菜单 -> 关机)"
    echo "  2. 拔掉 1401 U 盘 (留着当救援盘, 不要格式化)"
    echo "  3. 开机立刻反复按 F12, 选内置 macOS SSD 那一项"
    echo "     (不要选 Windows Boot Manager, 那是进 Windows 的)"
    echo "  4. 出现 OpenCore 菜单后选 Macintosh HD 进桌面"
    echo "  5. 连重启 2 次都正常 = 完成。开机直进 Windows 不算失败,"
    echo "     只是默认顺序问题, F12 手动选能进就行。"
    echo "=================================================="
  else
    echo "=================================================="
    echo "  已停下, 没有继续。把这个窗口截图回传。"
    echo "  日志在桌面: EFI拷贝日志.txt"
    echo "  U 盘别拔, 继续用 U 盘启动 macOS 没问题。"
    echo "=================================================="
  fi
  read -r -p "按回车关闭窗口..." _ || true
  exit "$code"
}
fail() { say "[停] $*"; cleanup_mount; pause_exit 1; }
cleanup_mount() {
  if [ -n "$MOUNT_DIR" ] && [ -d "$MOUNT_DIR" ]; then
    diskutil unmount "$MOUNT_DIR" >/dev/null 2>&1 || sudo diskutil unmount force "$MOUNT_DIR" >/dev/null 2>&1 || true
    rmdir "$MOUNT_DIR" 2>/dev/null || true
    MOUNT_DIR=""
  fi
}
trap cleanup_mount EXIT

# 从 diskutil info -plist 的 XML 里取一个键的值 (不用 python, 免得弹开发工具安装)
plist_get() { # $1=plist文本 $2=键名
  printf '%s\n' "$1" | awk -v key="<key>$2</key>" '
    index($0, key) { getline; gsub(/^[ \t]*<[^>]*>/, ""); gsub(/<\/[^>]*>[ \t]*$/, ""); print; exit }'
}
info_plist() { diskutil info -plist "$1" 2>/dev/null; }
whole_of() { printf '%s' "$1" | sed -E 's/s[0-9]+$//'; }

clear 2>/dev/null || true
mkdir -p "$BACKUP_ROOT" 2>/dev/null || true
say "=== 1401 一键拷 EFI 到内置盘 ==="

# ---------- 1. 找 U 盘上的源 EFI ----------
SRC_EFI="${EFI_SRC_DIR:-}"
if [ -z "$SRC_EFI" ]; then
  SCRIPT_DIR="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
  for cand in "$SCRIPT_DIR/EFI" "/Volumes/1401/EFI"; do
    if [ -f "$cand/OC/OpenCore.efi" ]; then SRC_EFI="$cand"; break; fi
  done
fi
if [ -z "$SRC_EFI" ] || [ ! -f "$SRC_EFI/BOOT/BOOTx64.efi" ] || [ ! -f "$SRC_EFI/OC/OpenCore.efi" ] || [ ! -f "$SRC_EFI/OC/config.plist" ]; then
  fail "找不到 U 盘上的 EFI (BOOT/OC 不全)。确认 1401 U 盘插着、桌面能看到 1401 卷, 再双击本文件。"
fi
SRC_VOL="$(dirname "$SRC_EFI")"
say "[ok] 源 (U 盘): $SRC_EFI"

# ---------- 2. 自动认目标: 当前 macOS 所在物理盘的 EFI 分区 ----------
ROOT_INFO="$(info_plist /)"
[ -n "$ROOT_INFO" ] || fail "读不到当前系统盘信息, 停下回传。"
PHYS="$(plist_get "$ROOT_INFO" APFSPhysicalStores)"
# APFSPhysicalStores 是数组, plist_get 取不到真值; 只认 diskXsY 格式, 否则走数组解析
case "$PHYS" in disk[0-9]*s[0-9]*) : ;; *) PHYS="" ;; esac
if [ -z "$PHYS" ]; then
  PHYS="$(printf '%s\n' "$ROOT_INFO" | awk '/<key>APFSPhysicalStores<\/key>/,/<\/array>/' \
          | awk '/<key>DeviceIdentifier<\/key>/{getline; gsub(/^[ \t]*<[^>]*>/,""); gsub(/<\/[^>]*>[ \t]*$/,""); print; exit}')"
fi
case "$PHYS" in disk[0-9]*s[0-9]*) : ;; *) PHYS="" ;; esac
if [ -z "$PHYS" ]; then PHYS="$(plist_get "$ROOT_INFO" ParentWholeDisk)"; fi
case "$PHYS" in disk[0-9]*) : ;; *) PHYS="" ;; esac
[ -n "$PHYS" ] || fail "认不出 macOS 所在物理盘, 停下回传。"
TARGET_WHOLE="$(whole_of "$PHYS")"
TARGET_ESP="${TARGET_WHOLE}s1"

ESP_INFO="$(info_plist "$TARGET_ESP")"
[ -n "$ESP_INFO" ] || fail "macOS 所在盘 $TARGET_WHOLE 没有 s1 分区, 停下回传。"
ESP_CONTENT="$(plist_get "$ESP_INFO" Content)"
ESP_INTERNAL="$(plist_get "$ESP_INFO" Internal)"
WHOLE_INFO="$(info_plist "$TARGET_WHOLE")"
WHOLE_INTERNAL="$(plist_get "$WHOLE_INFO" Internal)"
MEDIA_NAME="$(plist_get "$WHOLE_INFO" MediaName)"
TOTAL_SIZE="$(plist_get "$WHOLE_INFO" TotalSize)"
case "$ESP_CONTENT" in
  EFI|"EFI System Partition") : ;;
  *) fail "目标分区 $TARGET_ESP 不是 EFI 分区 (Content=$ESP_CONTENT), 停下回传, 不要自己改。" ;;
esac
# Internal 在 plist 里是 <true/>/<false/>, plist_get 取到的是空; 单独判
is_true() { printf '%s\n' "$1" | awk -v key="<key>$2</key>" 'index($0,key){getline; print ($0 ~ /<true\/>/) ? "yes" : "no"; exit}'; }
if [ "$(is_true "$WHOLE_INFO" Internal)" != "yes" ]; then
  fail "当前 macOS 好像是从外置盘/U 盘系统启动的 ($TARGET_WHOLE 不是内置盘)。先用 U 盘 OpenCore 进内置 SSD 的 macOS 桌面, 再双击本文件。"
fi
SRC_INFO="$(info_plist "$SRC_VOL")"
SRC_ID="$(plist_get "$SRC_INFO" DeviceIdentifier)"
if [ -n "$SRC_ID" ] && [ "$(whole_of "$SRC_ID")" = "$TARGET_WHOLE" ]; then
  fail "源和目标是同一块盘 ($TARGET_WHOLE), 这不正常, 停下回传。"
fi
SIZE_GB=""
if [ -n "$TOTAL_SIZE" ]; then SIZE_GB=" 约 $((TOTAL_SIZE / 1000000000))GB"; fi
say "[ok] 目标 (内置 macOS 盘): ${MEDIA_NAME:-$TARGET_WHOLE}$SIZE_GB 的 EFI 分区 $TARGET_ESP"
say "     (这是当前 macOS 所在的盘, 不是 Windows 盘)"

# ---------- 3. 一次确认 ----------
echo
echo "将把 U 盘的 BOOT + OC 拷到上面这块内置盘。Windows 盘不会被碰。"
echo "拷之前会自动备份到桌面「EFI备份-勿删」。"
read -r -p "确认无误, 输入 YES 回车开始 (输别的就取消): " ANSWER
if [ "$ANSWER" != "YES" ]; then say "已取消, 什么都没改。"; pause_exit 1; fi

echo "接下来要输你的 macOS 登录密码 (输的时候屏幕不显示, 输完回车):"
sudo -v || fail "密码验证失败, 停下。"

# ---------- 4. 备份源 ----------
SRC_BACKUP="$BACKUP_ROOT/EFI-U盘救援版-$STAMP"
mkdir -p "$SRC_BACKUP" || fail "桌面备份文件夹建不了。"
cp -R "$SRC_EFI" "$SRC_BACKUP/EFI" || fail "备份 U 盘 EFI 失败, 没动内置盘。"
[ -f "$SRC_BACKUP/EFI/OC/OpenCore.efi" ] || fail "备份不完整, 没动内置盘。"
say "[ok] 已备份 U 盘 EFI 到桌面 EFI备份-勿删"

# ---------- 5. 挂载目标 ESP ----------
MOUNT_DIR="$(mktemp -d /tmp/efi-target.XXXXXX)" || fail "建临时挂载点失败。"
if ! sudo diskutil mount -mountPoint "$MOUNT_DIR" "$TARGET_ESP" >/dev/null; then
  fail "挂载目标 EFI 分区 $TARGET_ESP 失败, 停下回传。"
fi
say "[ok] 已挂载目标 EFI 分区"

# Windows 盘的最后一道防线
if [ -d "$MOUNT_DIR/EFI/Microsoft" ]; then
  fail "挂到的分区里有 Microsoft 文件夹, 这是 Windows 的启动分区! 已停下, 什么都没拷、没删。截图回传。"
fi

# 备份内置 ESP 原样
if [ -d "$MOUNT_DIR/EFI" ]; then
  cp -R "$MOUNT_DIR/EFI" "$BACKUP_ROOT/EFI-内置盘原样-$STAMP" || fail "备份内置盘原 EFI 失败, 没改它。"
  say "[ok] 已备份内置盘原 EFI"
fi

# ---------- 6. 拷贝 (只换 BOOT/OC, 不动 APPLE 等其它) ----------
sudo mkdir -p "$MOUNT_DIR/EFI" || fail "目标 EFI 文件夹建不了。"
sudo rm -rf "$MOUNT_DIR/EFI/BOOT" "$MOUNT_DIR/EFI/OC"
sudo cp -R "$SRC_EFI/BOOT" "$MOUNT_DIR/EFI/" || fail "拷 BOOT 失败。U 盘还在, 继续用 U 盘启动, 截图回传。"
sudo cp -R "$SRC_EFI/OC" "$MOUNT_DIR/EFI/" || fail "拷 OC 失败。U 盘还在, 继续用 U 盘启动, 截图回传。"
sync
say "[ok] BOOT + OC 已拷入"

# ---------- 7. 校验 ----------
for f in "BOOT/BOOTx64.efi" "OC/OpenCore.efi" "OC/config.plist"; do
  [ -f "$MOUNT_DIR/EFI/$f" ] || fail "校验失败: 目标缺 $f。不要拔 U 盘测试, 截图回传。"
done
DIFF_OUT="$(diff -qr -x '.DS_Store' -x '.fseventsd' -x '.Spotlight-V100' "$SRC_EFI/BOOT" "$MOUNT_DIR/EFI/BOOT" 2>&1; diff -qr -x '.DS_Store' -x '.fseventsd' -x '.Spotlight-V100' "$SRC_EFI/OC" "$MOUNT_DIR/EFI/OC" 2>&1)"
if [ -n "$DIFF_OUT" ]; then
  say "$DIFF_OUT"
  fail "校验不一致 (上面是差异)。不要拔 U 盘测试, 截图回传。"
fi
say "[ok] 校验通过: 内置盘 EFI 与 U 盘完全一致"

cleanup_mount
trap - EXIT
pause_exit 0
