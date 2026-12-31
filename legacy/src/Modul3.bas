Attribute VB_Name = "Modul3"
Sub AbgleichAlt()
    On Error Resume Next
    Dim d As Object
    Set d = CreateObject("Scripting.Dictionary")
    Set ws = Worksheets("Auftrag")
    letzte = ws.Cells(65536, 1).End(xlUp).Row
    For r = 2 To letzte
        k = ws.Cells(r, 3).Value & "|" & ws.Cells(r, 4).Value & "|" & ws.Cells(r, 5).Value
        If Not d.Exists(k) Then d.Add k, 0
        d(k) = d(k) + ws.Cells(r, 6).Value
    Next r
    Set ws = Worksheets("Agentur")
    letzte = ws.Cells(65536, 1).End(xlUp).Row
    For r = 2 To letzte
        k = ws.Cells(r, 1).Value & "|" & ws.Cells(r, 3).Value & "|" & ws.Cells(r, 2).Value
        soll = d(k)
        ist = ws.Cells(r, 5).Value
        tol = 0.03
        ws.Cells(r, 1).Interior.ColorIndex = 4
        If Abs(ist - soll) / soll > tol Then ws.Cells(r, 1).Interior.ColorIndex = 6
        If soll = 0 Then ws.Cells(r, 1).Interior.ColorIndex = 3
    Next r
    MsgBox "fertig alt"
End Sub
