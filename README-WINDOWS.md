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
- 預設 zip 的 Torch 固定為 CPU 版。另有一個 NVIDIA zip，內含 CUDA 版 Torch（cu126，安裝包約 2.6 GB）
- 啟動時在子程序裡檢查 GPU：CPU 版 Torch 不會去載入 CUDA；CUDA 版必須先做完一次真實的小運算才會拿來轉錄。失敗、逾時或子程序崩潰都改回 CPU
- 有通過短片測試的 NVENC 才用來壓影片，正式編碼失敗會改回 libx264
- 選到的裝置寫在 `startup.log`，也顯示在視窗上方
- Whisper 由目前這個 Python 執行 `whisper_cli.py`，不呼叫帶有絕對路徑的 `whisper.exe`
- 設定在 `user-data\settings.json`，錯誤紀錄在 `user-data\logs\`
- 啟動前先檢查 Tk，失敗會打開記事本；Python 例外會跳出錯誤視窗並寫入 `startup.log`

## 支持環境

- Windows 10 或 Windows 11，64 位元。
- 建議至少 16 GB 記憶體與 20 GB 可用空間；長直播和大量成片需要更多空間。
- 免安裝版解壓縮後即可轉錄與渲染。只有使用者確認 AI 規劃時，所選逐字稿及選填的抽樣畫面才會送至 OpenAI API。

## 在 GitHub Actions 產生 zip

工作流程：`.github/workflows/portable-windows.yml`。

- 對 pull request、對 `windows-pc` 的 push，以及手動的 workflow_dispatch 都會跑。
- `windows-latest` 會執行 `packaging/build_portable_windows.ps1`。
- 建置完成後，把資料夾複製到 `C:\ymb-portable-smoke`，PATH 只留 `System32`，再跑渲染煙霧測試與視窗啟動測試。
- 通過後上傳 artifact，保留 14 天。

在已安裝 Python 3.11（含 Tk）的 Windows 上也可以自己建：

```powershell
pwsh ./packaging/build_portable_windows.ps1 -Output dist/YMB-P-Cut-Portable
```

結果：

- `dist/YMB-P-Cut-Portable/` 與 `dist/YMB-P-Cut-Portable-windows-x64.zip`：CPU 版，乾淨的 Windows runner 會啟動它並確認沒有 CUDA
- 加上 `-Variant gpu` 得到 `YMB-P-Cut-Portable-windows-x64-gpu.zip`。同一個沒有顯示卡的 runner 會再跑一次，確認 CUDA 版 Torch 仍能啟動並自動改用 CPU

不把 CUDA 放進預設 zip：那個 wheel 約 2.6 GB，多數沒有 NVIDIA 的電腦不需要下載，也少一次載入 CUDA 程式庫的機會。有顯示卡的電腦改拿 GPU zip，程式自己決定用不用。已在乾淨的 Windows runner 量到整包大小：CPU zip 1,165,935,321 bytes（約 1.09 GiB），GPU zip 4,175,934,033 bytes（約 3.89 GiB）。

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
- **轉錄很慢**：Windows 版使用 CPU Whisper，速度取決於處理器。
- **Windows SmartScreen**：此版本沒有程式碼簽章。請只從公司核准的倉庫或 Actions artifact 取得。
- **FFmpeg 授權**：隨附的是 GPL essentials 組建，見 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。
