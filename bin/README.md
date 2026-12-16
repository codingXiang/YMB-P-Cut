# bin

這個資料夾在免安裝版裡放隨附的 `ffmpeg.exe`、`ffprobe.exe` 與它們需要的 DLL。

執行檔不進 Git。Windows 建置腳本 `packaging/fetch_ffmpeg.ps1` 會下載固定版本的 Gyan FFmpeg essentials（含 libass，才能燒 ASS 字幕）並放進這裡。
