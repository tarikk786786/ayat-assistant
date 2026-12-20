Set fso = CreateObject("Scripting.FileSystemObject")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = baseDir
sh.Run """C:\Users\tarik\.local\bin\pythonw.exe"" """ & baseDir & "\main.py""", 0, False
