On Error Resume Next
Dim inPath, outPath
inPath = WScript.Arguments(0)
outPath = WScript.Arguments(1)
Set word = CreateObject("Word.Application")
word.Visible = False
word.DisplayAlerts = 0
Set doc = word.Documents.Open(inPath, False, True)
If Err.Number <> 0 Then
  WScript.Echo "OPENDOC_ERR " & Err.Number & " " & Err.Description
  word.Quit
  WScript.Quit 1
End If
doc.ExportAsFixedFormat outPath, 17
If Err.Number <> 0 Then
  WScript.Echo "EXPORT_ERR " & Err.Number & " " & Err.Description
  doc.Close False
  word.Quit
  WScript.Quit 2
End If
doc.Close False
word.Quit
WScript.Echo "OK " & outPath
