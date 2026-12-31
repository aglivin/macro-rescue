Attribute VB_Name = "Reise"
Sub AbrechnungErstellen()
    Set ws = Worksheets("Fahrten")
    Set aus = Worksheets("Abrechnung")
    letzte = ws.Cells(65536, 1).End(xlUp).Row
    For r = 2 To letzte
        kosten = 0
        If ws.Cells(r, 5).Value = "PKW" Then
            kosten = ws.Cells(r, 6).Value * 0.42
        ElseIf ws.Cells(r, 5).Value = "Bahn" Then
            kosten = ws.Cells(r, 7).Value
        End If
        kosten = kosten + Tagegeld(ws.Cells(r, 4).Value, ws.Cells(r, 3).Value)
        If ws.Cells(r, 8).Value > 14 Then kosten = kosten * 0.93
        aus.Cells(r, 1).Value = ws.Cells(r, 1).Value
        aus.Cells(r, 2).Value = Kurs(ws.Cells(r, 9).Value) * kosten
        If aus.Cells(r, 2).Value > 500 Then aus.Cells(r, 3).Interior.ColorIndex = 6
    Next r
End Sub

Function Tagegeld(stunden, ort)
    Dim betrag As Integer
    If stunden > 11 Then
        betrag = 26.4
    ElseIf stunden > 3 Then
        betrag = stunden * 2.2
    End If
    If InStr(ort, "Rom") > 0 Then betrag = betrag + 12
    Tagegeld = betrag
End Function

Function Kurs(waehrung)
    Kurs = 1
    On Error Resume Next
    Kurs = Application.WorksheetFunction.VLookup(waehrung, Worksheets("Kurse").Range("A2:B20"), 2, False)
End Function

Sub AbrechnungOhneTagegeld()
    For r = 2 To 200
        Worksheets("Abrechnung").Cells(r, 2).Value = Worksheets("Fahrten").Cells(r, 6).Value * 0.38
    Next r
End Sub
