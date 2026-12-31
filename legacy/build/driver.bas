Function Eigenschaft(n, v)
    Dim p As New com.sun.star.beans.PropertyValue
    p.Name = n
    p.Value = v
    Eigenschaft = p
End Function

Sub Protokoll(pfad, text)
    f = FreeFile
    Open pfad For Append As #f
    Print #f, text
    Close #f
End Sub

Sub RunMacro(quelle As String, ziel As String, makro As String, logPfad As String)
    On Error GoTo fehler
    doc = StarDesktop.loadComponentFromURL(ConvertToURL(quelle), "_blank", 0, Array(Eigenschaft("Hidden", False), Eigenschaft("MacroExecutionMode", 4)))
    s = doc.getScriptProvider().getScript("vnd.sun.star.script:" & makro & "?language=Basic&location=document")
    s.invoke(Array(), Array(), Array())
    doc.storeToURL(ConvertToURL(ziel), Array(Eigenschaft("FilterName", "Calc MS Excel 2007 XML")))
    doc.close(True)
    Protokoll(logPfad, "run ok")
    GoTo ende
fehler:
    Protokoll(logPfad, "run error " & Err & " line " & Erl & " " & Error$)
ende:
    StarDesktop.terminate()
End Sub
