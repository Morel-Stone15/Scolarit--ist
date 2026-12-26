Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
scriptDir = FSO.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = scriptDir
WshShell.Run "cmd.exe /c " & chr(34) & chr(34) & scriptDir & "\DEMARRER.bat" & chr(34) & chr(34), 0, False
Set WshShell = Nothing
Set FSO = Nothing
