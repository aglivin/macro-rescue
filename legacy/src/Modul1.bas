Attribute VB_Name = "Modul1"
Sub AbgleichStarten()
    ' NICHT ANFASSEN! Reihenfolge ist wichtig
    Application.ScreenUpdating = False
    Vorbereiten
    PlanHolen
    AuftragHolen
    TrackingHolen
    OnlineHolen
    AgenturHolen
    AmpelSetzen
    ListeErledigt
    Sheets("Start").Range("C9").Value = "fertig"
    Application.ScreenUpdating = True
End Sub

Sub Vorbereiten()
    Set ab = Worksheets("Abgleich")
    ab.Range("A5:H2000").ClearContents
    ab.Range("A5:H2000").Interior.ColorIndex = xlNone
    von = Sheets("Start").Range("C5").Value
    bis = Sheets("Start").Range("C6").Value
    z = 5
    For i = 1 To 8
        For j = 1 To 6
            For k = von To bis
                ab.Cells(z, 1).Value = Sheets("tmp2").Cells(i, 1).Value
                ab.Cells(z, 2).Value = Sheets("tmp2").Cells(j, 4).Value
                ab.Cells(z, 3).Value = k
                z = z + 1
            Next k
        Next j
    Next i
End Sub

Sub PlanHolen()
    Set ab = Worksheets("Abgleich")
    Set ws = Worksheets("Plan")
    letzte = ws.Cells(65536, 1).End(xlUp).Row
    For r = 5 To letzte
        brutto = ws.Cells(r, 7).Value
        rabatt = ws.Cells(r, 8).Value
        netto = brutto * (1 - rabatt) * 0.85
        z = Zeile(ws.Cells(r, 2).Value, ws.Cells(r, 3).Value, ws.Cells(r, 5).Value)
        If z > 0 Then
            ab.Cells(z, 4).Value = ab.Cells(z, 4).Value + netto
        End If
    Next r
End Sub

Sub AuftragHolen()
    Set ab = Worksheets("Abgleich")
    Set ws = Worksheets("Auftrag")
    letzte = ws.Cells(65536, 1).End(xlUp).Row
    For r = 2 To letzte
        If ws.Cells(r, 7).Value <> "storniert" Then
            betrag = ws.Cells(r, 6).Value
            If betrag >= 50 Then
                z = Zeile(ws.Cells(r, 3).Value, ws.Cells(r, 4).Value, ws.Cells(r, 5).Value)
                If z > 0 Then
                    ab.Cells(z, 5).Value = ab.Cells(z, 5).Value + betrag
                End If
            End If
        End If
    Next r
End Sub

Sub TrackingHolen()
    Set ab = Worksheets("Abgleich")
    Set ws = Worksheets("Tracking")
    letzte = ws.Cells(65536, 1).End(xlUp).Row
    For r = 2 To letzte
        If IsNumeric(ws.Cells(r, 6).Value) Then betrag = ws.Cells(r, 6).Value
        If betrag >= 50 Then
            m = FindeMarke(ws.Cells(r, 5).Value)
            If m <> "" Then
                kw = DatePart("ww", ws.Cells(r, 2).Value)
                ws.Cells(r, 8).Value = kw
                ws.Cells(r, 9).Value = m
                z = Zeile(m, ws.Cells(r, 3).Value, kw)
                If z > 0 Then
                    ab.Cells(z, 7).Value = ab.Cells(z, 7).Value + betrag
                End If
            End If
        End If
    Next r
End Sub

Sub OnlineHolen()
    Set ab = Worksheets("Abgleich")
    Set ws = Worksheets("Online")
    letzte = ws.Cells(65536, 1).End(xlUp).Row
    For r = 2 To letzte
        ' kein Betrag vorhanden, nur Anzahl!
        m = FindeMarke(ws.Cells(r, 4).Value)
        If m <> "" Then
            kw = DatePart("ww", ws.Cells(r, 2).Value)
            ws.Cells(r, 7).Value = kw
            ws.Cells(r, 8).Value = m
            z = Zeile(m, "Online", kw)
            If z > 0 Then
                ab.Cells(z, 7).Value = ab.Cells(z, 7).Value + 1
            End If
        End If
    Next r
End Sub

Sub AgenturHolen()
    Set ab = Worksheets("Abgleich")
    Set ws = Worksheets("Agentur")
    letzte = ws.Cells(65536, 1).End(xlUp).Row
    For r = 2 To letzte
        z = Zeile(ws.Cells(r, 1).Value, ws.Cells(r, 3).Value, ws.Cells(r, 2).Value)
        If z > 0 Then
            ab.Cells(z, 6).Value = ab.Cells(z, 6).Value + ws.Cells(r, 5).Value + ws.Cells(r, 7).Value
        End If
    Next r
End Sub
