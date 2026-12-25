param(
    [Parameter(Mandatory = $true)]
    [string]$PhotoPaths,
    [Parameter(Mandatory = $true)]
    [string]$Title,
    [Parameter(Mandatory = $true)]
    [string]$Body
)

Add-Type -AssemblyName System.Net.Http
$ct = New-Object System.Threading.CancellationToken $false

# Helper: Send CDP command and get response text
function Send-Cdp {
    param($ws, $id, $jsonCmd)
    $bytes = [Text.Encoding]::UTF8.GetBytes($jsonCmd)
    $null = $ws.SendAsync([ArraySegment[byte]]::new($bytes), [Net.WebSockets.WebSocketMessageType]::Text, $true, $ct)
    Start-Sleep -Milliseconds 2000
    for ($i = 0; $i -lt 30; $i++) {
        if ($ws.State -ne 'Open') { break }
        $buf = New-Object byte[] 131072
        $ar = $ws.ReceiveAsync([ArraySegment[byte]]::new($buf), $ct)
        $ar.Wait(5000)
        if ($ar.Result.Count -gt 0) {
            $text = [Text.Encoding]::UTF8.GetString($buf, 0, $ar.Result.Count)
            if ($text.Contains("`"id`":$id")) { return $text }
        } else { break }
    }
    return "TIMEOUT"
}

# Helper: Parse JSON string and get a value by path
function Get-JsonValue {
    param($jsonText, $key)
    try {
        $obj = $jsonText | ConvertFrom-Json
        return $obj
    } catch {
        return $null
    }
}

Write-Output "=== 小红书发布脚本开始 ==="

# 1. Find publish tab
$tabs = Invoke-RestMethod "http://127.0.0.1:9222/json" -UseBasicParsing
$pubTab = $null
foreach ($tab in $tabs) {
    if ($tab.url -like "*publish/publish*") { $pubTab = $tab; break }
}
if (-not $pubTab) {
    foreach ($tab in $tabs) {
        if ($tab.url -like "*creator*" -or $tab.title -like "*创作*") { $pubTab = $tab; break }
    }
    if ($pubTab) {
        $w = New-Object System.Net.WebSockets.ClientWebSocket
        $w.Options.KeepAliveInterval = [TimeSpan]::FromSeconds(30)
        $null = $w.ConnectAsync([System.Uri]$pubTab.webSocketDebuggerUrl, $ct)
        if ($w.State -eq 'Open') {
            $null = Send-Cdp $w 1 '{"id":1,"method":"Page.navigate","params":{"url":"https://creator.xiaohongshu.com/publish/publish"}}'
            Start-Sleep -Seconds 4
        }
        $w.Dispose()
    }
}
if (-not $pubTab) { Write-Output "ERROR: no login tab"; exit 1 }
Write-Output "Tab: $($pubTab.url)"

# 2. Connect WebSocket
$ws = New-Object System.Net.WebSockets.ClientWebSocket
$ws.Options.KeepAliveInterval = [TimeSpan]::FromSeconds(30)
$null = $ws.ConnectAsync([System.Uri]$pubTab.webSocketDebuggerUrl, $ct)
Start-Sleep -Seconds 3

if ($ws.State -eq 'Open') {
    # ---- Upload photo ----
    Write-Output "--- Upload ---"
    # Get file input element via DOM.querySelector to preserve object reference
    $r1 = Send-Cdp $ws 1 '{"id":1,"method":"Runtime.evaluate","params":{"expression":"document.querySelector('"'"'input[type=file]'"'"')","objectGroup":"upload"}}'
    Write-Output "Eval: $r1"

    # Try to extract objectId
    $objectId = ""
    if ($r1 -match '"objectId":"([^"]+)"') {
        $objectId = $Matches[1]
        Write-Output "objectId: $objectId"
    }

    if ($objectId -ne "") {
        $photos = $PhotoPaths | ConvertFrom-Json
        $filesJson = $photos | ForEach-Object { '"' + $_.Replace('\', '\\') + '"' }
        $filesArray = "[" + ($filesJson -join ",") + "]"
        $uploadCmd = '{"id":2,"method":"DOM.setFileInputFiles","params":{"objectId":"' + $objectId + '","files":' + $filesArray + '}}'
        $r2 = Send-Cdp $ws 2 $uploadCmd
        Write-Output "Upload: OK"
        Start-Sleep -Seconds 4
    } else {
        Write-Output "WARN: No file input found, trying click upload area"
    }

    # ---- Fill title ----
    Write-Output "--- Title ---"
    $titleEscaped = $Title -replace '"', '\"'
    $titleCode = '(function(){var inputs=document.querySelectorAll("input");for(var i=0;i<inputs.length;i++){var p=inputs[i].placeholder||"";if(p.indexOf("标题")>=0||p.indexOf("title")>=0||p.indexOf("Title")>=0){var ns=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,"value").set;ns.call(inputs[i],"' + $titleEscaped + '");inputs[i].dispatchEvent(new Event("input",{bubbles:true}));inputs[i].dispatchEvent(new Event("change",{bubbles:true}));return "OK:"+p;}}return "NF:"+inputs.length;})()'
    $cmdTitle = '{"id":3,"method":"Runtime.evaluate","params":{"expression":"' + $titleCode + '"}}'
    $r3 = Send-Cdp $ws 3 $cmdTitle
    Write-Output "Title: $r3"

    # ---- Fill body ----
    Write-Output "--- Body ---"
    $bodyJson = $Body | ConvertTo-Json
    $bodyCode = '(function(){var bt=' + $bodyJson + ';var divs=document.querySelectorAll("[contenteditable=true]");for(var i=0;i<divs.length;i++){if(divs[i].textContent.trim().length===0||divs[i].textContent.indexOf("说点什么")>=0){divs[i].focus();var sel=window.getSelection();sel.selectAllChildren(divs[i]);document.execCommand("insertText",false,bt);return "OK:"+bt.length;}}return "NF:"+divs.length;})()'
    $cmdBody = '{"id":4,"method":"Runtime.evaluate","params":{"expression":"' + $bodyCode + '"}}'
    $r4 = Send-Cdp $ws 4 $cmdBody
    Write-Output "Body: $r4"

    Start-Sleep -Seconds 2

    # ---- Publish ----
    Write-Output "--- Publish ---"
    $r5 = Send-Cdp $ws 5 '{"id":5,"method":"Runtime.evaluate","params":{"expression":"(function(){var btn=document.querySelector(\"xhs-publish-btn\");if(!btn)return\"NF:btn\";if(typeof btn._onPublish===\"function\"){btn._onPublish();return\"OK:_onPublish\";}return\"NF:type=\"+(typeof btn._onPublish);})()"}}'
    Write-Output "Publish: $r5"

    Start-Sleep -Seconds 5

    # ---- Check result ----
    $r6 = Send-Cdp $ws 6 '{"id":6,"method":"Runtime.evaluate","params":{"expression":"document.location.href"}}'
    Write-Output "URL: $r6"

    $ws.Dispose()
}

Write-Output "=== 结束 ==="
