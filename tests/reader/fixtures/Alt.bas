Attribute VB_Name = "Alt"
Sub StartAlt()
    On Error Resume Next
    tol = 0.03
    Worksheets("Ergebnis").Cells(1, 1).Value = tol
End Sub
