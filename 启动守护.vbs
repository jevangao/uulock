Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
scriptPath = scriptDir & "\uu_auto_lock.py"

On Error Resume Next
WshShell.Run "pythonw.exe """ & scriptPath & """", 0, False
If Err.Number <> 0 Then
    Err.Clear
    WshShell.Run "pyw.exe -3 """ & scriptPath & """", 0, False
End If
