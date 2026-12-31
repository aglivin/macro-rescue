Attribute VB_Name = "Modul2"
Function FindeMarke(txt)
    FindeMarke = ""
    t = UCase(txt)
    For i = 1 To 8
        If InStr(t, UCase(Sheets("tmp2").Cells(i, 1).Value)) > 0 Then
            FindeMarke = Sheets("tmp2").Cells(i, 1).Value
            Exit For
        End If
    Next i
    ' wg. Mail vom 14.3.
    If FindeMarke = "" And InStr(t, "BRENNHOF") > 0 Then FindeMarke = "Brenhof"
End Function

Function Zeile(m, g, kw)
    Zeile = 0
    von = Sheets("Start").Range("C5").Value
    bis = Sheets("Start").Range("C6").Value
    If kw < von Or kw > bis Then Exit Function
    a = 0
    b = 0
    For i = 1 To 8
        If Sheets("tmp2").Cells(i, 1).Value = m Then a = i
    Next i
    For i = 1 To 6
        If Sheets("tmp2").Cells(i, 4).Value = g Then b = i
    Next i
    If a = 0 Or b = 0 Then Exit Function
    n = bis - von + 1
    Zeile = 5 + (a - 1) * 6 * n + (b - 1) * n + kw - von
End Function

Sub AmpelSetzen()
    Set ab = Worksheets("Abgleich")
    letzte = ab.Cells(65536, 1).End(xlUp).Row
    For r = 5 To letzte
        m = ab.Cells(r, 1).Value
        g = ab.Cells(r, 2).Value
        kw = ab.Cells(r, 3).Value
        If m = "Kestrin" And kw < 36 Then
            ab.Range("D" & r & ":G" & r).ClearContents
            GoTo weiter
        End If
        abgabe = 1.05
        If g = "Online" Then abgabe = 1
        pl = Round(ab.Cells(r, 4).Value * abgabe, 0)
        au = Round(ab.Cells(r, 5).Value * abgabe, 0)
        ag = Round(ab.Cells(r, 6).Value, 0)
        If g = "Online" Then
            tr = ab.Cells(r, 7).Value
        Else
            ' 0.62 passt meistens
            tr = Round(ab.Cells(r, 7).Value * 0.62 * abgabe, 0)
        End If
        If pl > 0 Then ab.Cells(r, 4).Value = pl
        If au > 0 Then ab.Cells(r, 5).Value = au
        If ag > 0 Then ab.Cells(r, 6).Value = ag
        If tr > 0 Then ab.Cells(r, 7).Value = tr
        If pl = 0 And au = 0 And ag = 0 And tr = 0 Then GoTo weiter
        tol = 0.1
        If g = "TV" Or g = "Hörfunk" Then tol = 0.05
        farbe = 4
        If ag = 0 Then
            If au > 0 Or tr > 0 Then
                farbe = 3
            Else
                farbe = 6
            End If
        Else
            If pl = 0 Then farbe = 6
            If au = 0 Then
                farbe = 6
            Else
                If Abs(ag - au) / au > tol Then farbe = 6
            End If
            If tr > 0 And g <> "Online" Then
                If Abs(tr - ag) / ag > tol Then farbe = 6
            End If
        End If
        ab.Cells(r, 8).Interior.ColorIndex = farbe
weiter:
    Next r
End Sub

Sub ListeErledigt()
    Set ab = Worksheets("Abgleich")
    Set st = Worksheets("Status")
    st.Range("A4:D2000").ClearContents
    letzte = ab.Cells(65536, 1).End(xlUp).Row
    z = 4
    For r = 5 To letzte
        farbe = ab.Cells(r, 8).Interior.ColorIndex
        s = ""
        If farbe = 4 Then s = "erledigt"
        If farbe = 6 Then s = "prüfen"
        If farbe = 3 Then s = "fehlt"
        If s <> "" Then
            st.Cells(z, 1).Value = ab.Cells(r, 1).Value
            st.Cells(z, 2).Value = ab.Cells(r, 2).Value
            st.Cells(z, 3).Value = ab.Cells(r, 3).Value
            st.Cells(z, 4).Value = s
            z = z + 1
        End If
    Next r
End Sub
