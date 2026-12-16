# 第三方元件

免安裝版為了在沒有安裝任何開發工具的 Windows 電腦上執行，會一併帶入下列元件。是否對外散布，請由公司確認授權。

## Python

使用 Python Software Foundation 發行的 CPython 3.11 Windows 組建，依 PSF License 隨應用程式資料夾散佈。免安裝版另寫入 `python3xx._pth`，避免去讀取電腦上其他 Python 安裝。

## FFmpeg

建置腳本下載並打包 Gyan 的 **ffmpeg essentials** 固定版本：

`2026-12-14-git-60a52807d7`

這個組建是 GPL，含 libx264 與 libass（燒錄 ASS 字幕需要 libass）。壓縮檔裡的授權文字會複製到免安裝資料夾的 `bin\FFMPEG-LICENSE.txt`。

若公司要把這個程式交給客戶或放到公司以外的電腦，需要確認 GPL 義務（附上授權、提供對應 FFmpeg 原始碼的方式）。只在公司內部使用時，仍建議由負責人書面確認。本程式沒有改 FFmpeg 原始碼。

下載位置：<https://github.com/GyanD/codexffmpeg/releases/tag/2026-12-14-git-60a52807d7>

## PyTorch、OpenAI Whisper、OpenCC、Numba

依各自的授權安裝進隨附的 Python。CPU zip 使用 `requirements-windows.lock.txt` 的 **CPU** 版 Torch（`2.14.1+cpu`，wheel 約 124 MB）。NVIDIA zip 使用 `requirements-windows-gpu.lock.txt` 的 `2.14.1+cu130`（Windows wheel 1,990,594,787 bytes）。這個組建含 sm_75 到 sm_120，需要 NVIDIA 驅動 580 或更新；沒有可用 GPU 時會改回 CPU，不應讓視窗直接結束。

Whisper `small` 模型權重會在建置時下載到 `models\small.pt`，只供本機轉錄，不會在建置或執行時上傳影片。

## 字型

`assets/fonts/NotoSansCJKtc-Regular.otf` 依 SIL Open Font License 附上，授權全文在 `assets/fonts/OFL.txt`。

## 尚未處理、需要負責人決定

- **程式碼簽章與 SmartScreen**：目前沒有憑證，無法簽章。從瀏覽器下載的 zip 可能被 SmartScreen 或防毒軟體攔截。
- **FFmpeg GPL**：見上文。若不能接受 GPL 元件，需要改接別的、含 libass 的 FFmpeg 組建或自行編譯。
- **舊顯示卡**：GPU zip 不含 Maxwell、Pascal、Volta。那些電腦用 CPU zip。
- **自動發布**：同事從 GitHub Release 下載。推上 `windows-pc` 會更新預覽版 `windows-pc-latest`。`v*` tag 建立正式 Release。同一時間也把 zip 推到 GHCR，給維護人員留存。pull request 不會發布。Actions artifact 仍會上傳，保留 14 天。
