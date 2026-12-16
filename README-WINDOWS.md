# YMB P-Cut Windows 版

## 給同事的版本：免安裝

使用者不要再在每一台電腦上安裝 Python 和 FFmpeg。請下載 GitHub Actions 產出的 zip：

1. 打開本倉庫的 Actions，選工作流程 **Portable Windows**。
2. 選一次成功的執行。
3. 在 Artifacts 下載 **YMB-P-Cut-Portable-windows-x64**。
4. 完整解壓縮後，雙擊 **啟動 YMB P-Cut.vbs**。

操作說明：[免安裝版說明.md](免安裝版說明.md)。

Word 說明書仍在：[下載 YMB P-Cut Windows 版安裝與使用說明書（Word）](docs/YMB-P-Cut-Windows-安裝與使用說明書.docx)。介面上的剪片步驟見 [程式使用說明書](程式使用說明書-Windows.md)。

## 為什麼舊的複製方式會閃退

開發機上的 `.venv` 會記住那台電腦的 Python 絕對路徑。把資料夾拷到別的電腦後，`pythonw.exe` 找不到原來的 Python，視窗不會出現，也不會留下錯誤。FFmpeg 以前靠 winget 裝到系統 PATH，新電腦沒裝、或裝完還沒重新開機，剪片就會失敗。`pip install torch` 若沒有釘版本，Windows 上會裝到 CUDA 版，沒有對應 NVIDIA 程式庫的電腦一載入就結束。

免安裝版改為：

- 資料夾裡自帶 Python 3.11（含 Tk）與 `python3xx._pth`，不讀取電腦上其他 Python
- `bin` 裡自帶含 ASS 字幕的 FFmpeg／FFprobe
- 預設 zip 的 Torch 固定為 CPU 版。另有一個 NVIDIA zip，內含 CUDA 13.0 版 Torch（`2.14.1+cu130`，wheel 1,990,594,787 bytes，約 1.85 GiB）
- 啟動時在子程序裡檢查 GPU：CPU 版 Torch 不會去載入 CUDA；CUDA 版必須先做完一次真實的小運算才會拿來轉錄。失敗、逾時或子程序崩潰都改回 CPU
- 有通過 256×256 短片測試的 NVENC 才用來壓影片，正式編碼失敗會改回 libx264
- 選到的裝置寫在 `startup.log` 一次，並顯示在視窗工具列下方的整行（視窗變窄時會換行）
- Whisper 由目前這個 Python 執行 `whisper_cli.py`，不呼叫帶有絕對路徑的 `whisper.exe`
- 設定在 `user-data\settings.json`，錯誤紀錄在 `user-data\logs\`
- 啟動前先檢查 Tk，失敗會打開記事本；Python 例外會跳出錯誤視窗並寫入 `startup.log`

## 支持環境

- Windows 10 或 Windows 11，64 位元。
- 建議至少 16 GB 記憶體與 20 GB 可用空間；長直播和大量成片需要更多空間。
- 免安裝版解壓縮後即可轉錄與渲染。只有使用者確認 AI 規劃時，所選逐字稿及選填的抽樣畫面才會送至 OpenAI API。

## 在 GitHub Actions 產生 zip

工作流程：`.github/workflows/portable-windows.yml`。

- 對 pull request、對 `windows-pc` 的 push、對 `v*` tag，以及手動的 workflow_dispatch 都會建置並上傳 Actions artifact，保留 14 天。
- `windows-latest` 會執行 `packaging/build_portable_windows.ps1`。
- 建置完成後，把資料夾複製到 `C:\ymb-portable-smoke`，PATH 只留 `System32`，再跑渲染煙霧測試與視窗啟動測試。
- 只有推上 `windows-pc` 或 `v*` tag 時，才把兩個 zip 推到 GHCR。pull request 不會推套件，也不會發 Release。
- 推上 `v*` tag 時另外建立 GitHub Release，附上 SHA256。NVIDIA zip 若達到 2 GiB，會分成 1.9 GB 的 `.001`、`.002`……，並附上 `rejoin-gpu-zip.bat`（`copy /b`）與 `rejoin-gpu-zip.ps1`。

## 用 ORAS 下載

安裝 [ORAS](https://oras.land/docs/installation)。CPU 與 NVIDIA 版是兩個套件。`windows-pc` 分支最新的成功建置標成 `windows-pc` 和 `latest`；某個版本 tag 則用那個 tag（例如 `v1.2.3`）。七碼 git sha 是不會改動的標籤。

```powershell
oras login ghcr.io
oras pull ghcr.io/codingxiang/ymb-p-cut-portable-cpu:windows-pc
oras pull ghcr.io/codingxiang/ymb-p-cut-portable-gpu:windows-pc
```

套件若是公開的，可略過 `oras login`。若拉取被拒絕，用具有 `read:packages` 的 GitHub token 登入。GHCR 單層上限是 10 GB。若整包被登錄拒絕，同一個 tag 會改放 `.001` 分段和重組腳本，接回方式與 Release 相同。

從 Release 下載 NVIDIA 分段時，把 `YMB-P-Cut-Portable-windows-x64-gpu.zip.*`、兩個重組腳本和 `SHA256SUMS.txt` 放在同一資料夾，再執行 `rejoin-gpu-zip.bat` 或：

```powershell
powershell -ExecutionPolicy Bypass -File .\rejoin-gpu-zip.ps1
```

PowerShell 腳本會核對接回後的 SHA256。然後完整解壓縮，雙擊 **啟動 YMB P-Cut.vbs**。

在已安裝 Python 3.11（含 Tk）的 Windows 上也可以自己建：

```powershell
pwsh ./packaging/build_portable_windows.ps1 -Output dist/YMB-P-Cut-Portable
```

結果：

- `dist/YMB-P-Cut-Portable/` 與 `dist/YMB-P-Cut-Portable-windows-x64.zip`：CPU 版，乾淨的 Windows runner 會啟動它並確認沒有 CUDA
- 加上 `-Variant gpu` 得到 `YMB-P-Cut-Portable-windows-x64-gpu.zip`。同一個沒有顯示卡的 runner 會再跑一次，確認 CUDA 版 Torch 仍能啟動並自動改用 CPU，並檢查 `torch.cuda.get_arch_list()` 含 `sm_120`

## NVIDIA 版選 cu130 的原因

GPU zip 使用 `torch==2.14.1+cu130`（索引 `https://download.pytorch.org/whl/cu130`）。Windows 的這個 wheel 是 1,990,594,787 bytes。PyTorch 2.14.1 原始碼裡的 x86_64 架構表是：

| 組建 | 這個 torch 版本有沒有 Windows wheel | 含有的架構 | Windows 驅動下限 |
|---|---|---|---|
| cu126 | 有，2,602,753,280 bytes | sm_50、sm_60、sm_70、sm_75、sm_80、sm_86、sm_90 | CUDA 12.6 Update 3 為 561.17 或更新 |
| cu128 | 沒有。cu128 索引上的 2.14.1 不存在，最新 Windows 組建是 2.11.0 | 不適用 | CUDA 12.8 GA 為 570.65 或更新 |
| cu130 | 有，1,990,594,787 bytes | sm_75、sm_80、sm_86、sm_90、sm_100、sm_120 | CUDA 13.x 為 580 或更新 |
| cu132 | 有，架構與 cu130 相同 | sm_75 到 sm_120 | 比 CUDA 13.0 更高 |

RTX 50 系列（含這次實測的 RTX 5070 Ti Laptop，compute capability 12.0 / sm_120）在 cu126 上會出現 `torch.cuda.is_available()` 為真，第一個真正的運算卻是 `no kernel image is available for execution on the device`。cu130 含有 sm_120，實機上 Whisper small 的 FP16 已能在這張卡跑完。

cu128 驅動下限較低，也比較可能留住更舊的顯示卡，但 torch 2.14.1 沒有這個組建，所以不能用它同時保住舊卡和 Blackwell。cu132 沒有多覆蓋任何架構，驅動要求又更高。cu130 是這個 torch 版本裡能跑 sm_120、驅動要求又比較低的選擇。

代價是 Maxwell（sm_50）、Pascal（GTX 10 系列，sm_60）和 Volta（sm_70）不在 cu130 裡。那些電腦請用 CPU zip。Turing（sm_75，例如 RTX 20）以後的卡，在驅動 580 或更新時可以使用 GPU zip。實測機的驅動 621.47 高於這個下限。驅動較舊時，程式的小運算測試會失敗並改回 CPU，視窗仍會開。

NVENC 測試用 256×256、yuv420p。64×64 和 144×144 會被拒絕（`Frame Dimension less than the minimum supported value`），160×160 與 1920×1080 可以。正式編碼是 preset p5、VBR、CQ 28、`-b:v 0`、`-maxrate 2500k`、`-bufsize 5000k`。同一批約 20 秒的 1080×1920 燒錄字幕片段，CQ 20 的 NVENC 約 6.4 Mbps，libx264 CRF 20 約 2.2 Mbps；CQ 28 加上 2.5 Mbps 上限是為了讓檔案大小靠近 CPU 編碼。那次 CQ 20 的速度是 8.2 秒對 libx264 的 20.8 秒，SSIM 0.998、PSNR 50 dB。CI 沒有 NVIDIA GPU，畫質要在實機再確認。

預設 zip 仍不附 CUDA。沒有 NVIDIA 的電腦不必下載這 1.85 GiB。CPU zip 在乾淨的 Windows runner 上是 1,165,938,343 bytes（約 1.09 GiB）。GPU zip 的位元組數以該次 Actions artifact 與建置紀錄的 `Portable zip` 為準；cu130 wheel 比 cu126 wheel 少約 0.57 GiB。

## 從原始碼安裝（僅供開發）

這不是給一般使用者的方式。虛擬環境不能複製到別的電腦。

1. 從 `windows-pc` 分支下載 ZIP 並完整解壓縮。
2. 雙擊 **安裝 Windows.bat**。
3. 安裝程式會在需要時用 winget 安裝 Python 3.11，把 FFmpeg 下載到程式目錄的 `bin`（不再安裝到系統），並依 `requirements-windows.lock.txt` 安裝 CPU 版 Torch。
4. 之後雙擊 **開始 Windows.bat**。

詳細步驟仍寫在 [從 GitHub 安裝說明](從GitHub安裝說明-Windows.md)。

## Windows 與 Mac 版本差異

- Windows 不支援 Apple MLX，因此使用 OpenAI Whisper `small` 作為預設本機轉錄模型，也可在介面改選 `medium`。
- OpenAI API 金鑰保存於 Windows 認證管理員，不會寫入專案檔案。
- 專案預設放在 `%USERPROFILE%\Documents\YMB P-Cut Projects`。
- 免安裝版的程式設定在資料夾內的 `user-data\settings.json`。開發用安裝的設定仍在 `%APPDATA%\YMB P-Cut\settings.json`。
- 輸出格式與 Mac 版相同：1080×1920、H.264／AAC MP4、ASS 中文字幕與來源時間碼 manifest。

## 交接

把免安裝 zip 交給下一位同仁，由對方自己解壓縮。專案資料請另外複製。API 金鑰必須由接手者重新保存。

## 常見問題

- **程式沒有出現**：開 `user-data\logs\preflight.txt` 與 `startup.log`，或雙擊「診斷啟動.bat」。
- **轉錄很慢**：CPU zip 使用 CPU Whisper。NVIDIA zip 在驅動 580 或更新、且顯示卡是 Turing 以後（含 RTX 50 的 sm_120）時會用 CUDA；視窗工具列下方會寫目前的裝置。
- **Windows SmartScreen**：此版本沒有程式碼簽章。請只從公司核准的倉庫或 Actions artifact 取得。
- **FFmpeg 授權**：隨附的是 GPL essentials 組建，見 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。
