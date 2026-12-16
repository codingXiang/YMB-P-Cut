Option Explicit

Dim fso, shell, root, logDir, pythonExe, pythonw, exitCode, systemRoot, readyFlag

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("Wscript.Shell")
root = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = root
systemRoot = shell.ExpandEnvironmentStrings("%SystemRoot%")

Dim env
Set env = shell.Environment("PROCESS")
env("YMB_PCUT_PORTABLE") = "1"
env("PYTHONNOUSERSITE") = "1"
env("PYTHONDONTWRITEBYTECODE") = "1"
env("PYTHONUTF8") = "1"
env("PYTHONIOENCODING") = "utf-8"
env("KMP_DUPLICATE_LIB_OK") = "TRUE"
env("NUMBA_CACHE_DIR") = root & "\user-data\cache\numba"
env("PATH") = root & "\python;" & root & "\bin;" & systemRoot & "\System32;" & systemRoot
If fso.FolderExists(root & "\python\tcl\tcl8.6") Then env("TCL_LIBRARY") = root & "\python\tcl\tcl8.6"
If fso.FolderExists(root & "\python\tcl\tk8.6") Then env("TK_LIBRARY") = root & "\python\tcl\tk8.6"

logDir = root & "\user-data\logs"
If Not fso.FolderExists(root & "\user-data") Then fso.CreateFolder root & "\user-data"
If Not fso.FolderExists(root & "\user-data\cache") Then fso.CreateFolder root & "\user-data\cache"
If Not fso.FolderExists(logDir) Then fso.CreateFolder logDir

pythonExe = root & "\python\python.exe"
pythonw = root & "\python\pythonw.exe"
If Not fso.FileExists(pythonExe) Then
  MsgBox "Cannot find the portable Python runtime:" & vbCrLf & pythonExe & vbCrLf & vbCrLf & "Unzip the whole folder before starting.", vbCritical, "YMB P-Cut"
  WScript.Quit 1
End If

exitCode = shell.Run("""" & pythonExe & """ """ & root & "\preflight_tk.py""", 0, True)
If exitCode <> 0 Then
  MsgBox "YMB P-Cut could not start." & vbCrLf & "Please send user-data\logs\preflight.txt to the maintainer.", vbCritical, "YMB P-Cut"
  shell.Run "notepad """ & logDir & "\preflight.txt""", 1, False
  WScript.Quit exitCode
End If

readyFlag = logDir & "\gui.ready"
If fso.FileExists(readyFlag) Then fso.DeleteFile readyFlag, True
If env("YMB_PCUT_VBS_CHECK") = "1" Then
  exitCode = shell.Run("""" & pythonExe & """ """ & root & "\windows_launcher.py"" --vbs-check", 0, True)
  If exitCode <> 0 Or Not fso.FileExists(readyFlag) Then
    WScript.Echo "vbs-check failed exit=" & exitCode
    WScript.Quit 1
  End If
  WScript.Echo "vbs-check-ok"
  WScript.Quit 0
End If
exitCode = shell.Run("""" & pythonw & """ """ & root & "\windows_launcher.py""", 0, True)
' pythonw exits nonzero when the window is killed after a normal start.
' Only a missing ready flag means the window never came up.
If exitCode <> 0 Then
  If Not fso.FileExists(readyFlag) Then
    MsgBox "YMB P-Cut stopped during startup." & vbCrLf & "Log: user-data\logs\startup.log", vbCritical, "YMB P-Cut"
    If fso.FileExists(logDir & "\startup.log") Then
      shell.Run "notepad """ & logDir & "\startup.log""", 1, False
    End If
  End If
End If
WScript.Quit exitCode
