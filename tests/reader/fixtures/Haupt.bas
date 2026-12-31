Attribute VB_Name = "Haupt"
Const SPALTE_BETRAG = 3
Public Const SATZ = 0.85

Sub Start()
    ' Reihenfolge lassen
    Dim summe As Integer
    Set ws = Worksheets("Daten")
    Set ziel = Worksheets("Ergebnis")
    For r = 2 To 20
        If IsNumeric(ws.Cells(r, SPALTE_BETRAG).Value) Then betrag = ws.Cells(r, SPALTE_BETRAG).Value
        If betrag >= 50 And ws.Cells(r, 4).Value <> "storniert" Then
            kw = DatePart("ww", ws.Cells(r, 1).Value)
            ziel.Cells(r, 1).Value = Round(betrag * SATZ, 2)
            ziel.Cells(r, 2).Value = kw
            ziel.Cells(r, 3).Interior.ColorIndex = Farbe(betrag)
        End If
    Next r
    With ziel
        .Range("E1").Value = _
            Faktor("TV")
    End With
End Sub

Function Farbe(wert)
    Farbe = 4
    If wert > 1000 Then Farbe = 3
End Function

Function Faktor(medium)
    Faktor = Sheets("tmp").Cells(1, 2).Value
End Function
