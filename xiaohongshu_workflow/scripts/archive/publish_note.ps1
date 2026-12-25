<#
.SYNOPSIS
    通过 Chrome CDP 发布小红书图文笔记
.DESCRIPTION
    自动化发布小红书图文笔记：上传照片 → 填写标题 → 填写正文(含话题) → 发布
.PARAMETER PhotoPaths
    照片文件的绝对路径数组 (JSON 格式字符串)
.PARAMETER Title
    笔记标题
.PARAMETER Body
    笔记正文（含话题标签）
.EXAMPLE
    .\publish_note.ps1 -PhotoPaths '["C:\photos\cat1.jpg","C:\photos\cat2.jpg"]' -Title "我的猫咪" -Body "正文内容`n`n#话题1 #话题2"
#>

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

# === 辅助函数 ===

function Get-Tabs {
    return Invoke-RestMethod "http://127.0.0.1:9222/json" -UseBasicParsing
}

function Send-CdpCommand {
    param($ws, $id, $jsonCommand)
    $bytes = [Text.Encoding]::UTF8.GetBytes($jsonCommand)
    $ws.SendAsync([ArraySegment[byte]]::new($bytes), [Net.WebSockets.WebSocketMessageType]::Text, $true, $ct).Wait(5000)
    Start-Sleep -Milliseconds 1500
    
    for ($i = 0; $i -lt 30; $i++) {
        if ($ws.State -ne 'Open') { break }
        $buf = New-Object byte[] 131072
        $task = $ws.ReceiveAsync([ArraySegment[byte]]::new($buf), $ct)
        $task.Wait(5000)
        if ($task.Result.Count -gt 0) {
            $text = [Text.Encoding]::UTF8.GetString($buf, 0, $task.Result.Count)
            if ($text.Contains('"id":' + $id)) { return $text }
        } else { break }
    }
    return "TIMEOUT"
}

# === 主流程 ===

Write-Output "=== 小红书发布脚本开始 ==="

# 1. 找到发布页标签
$tabs = Get-Tabs
$pubTab = $null
foreach ($tab in $tabs) {
    if ($tab.url -like "*publish/publish*") { $pubTab = $tab; break }
}
# 如果没找到发布页，找 note-manager 页导航过去
if (-not $pubTab) {
    foreach ($tab in $tabs) {
        if ($tab.url -like "*creator*" -or $tab.title -like "*创作*") { $pubTab = $tab; break }
    }
    if ($pubTab) {
        $ws = New-Object System.Net.WebSockets.ClientWebSocket
        $ws.Options.KeepAliveInterval = [TimeSpan]::FromSeconds(30)
        $ws.ConnectAsync([System.Uri]$pubTab.webSocketDebuggerUrl, $ct).Wait(10000)
        if ($ws.State -eq 'Open') {
            Send-CdpCommand $ws 1 '{"id":1,"method":"Page.navigate","params":{"url":"https://creator.xiaohongshu.com/publish/publish"}}'
            Start-Sleep -Seconds 4
        }
        $ws.Dispose()
    }
}
if (-not $pubTab) { Write-Output "ERROR: 未找到已登录的小红书标签页"; exit 1 }
Write-Output "使用标签: $($pubTab.url)"

# 2. 上传照片
$ws = New-Object System.Net.WebSockets.ClientWebSocket
$ws.Options.KeepAliveInterval = [TimeSpan]::FromSeconds(30)
$ws.ConnectAsync([System.Uri]$pubTab.webSocketDebuggerUrl, $ct).Wait(10000)

if ($ws.State -eq 'Open') {
    # 获取文件输入元素
    $evalResult = Send-CdpCommand $ws 1 '{"id":1,"method":"Runtime.evaluate","params":{"expression":"document.querySelector(\"input.upload-input,input[type=file]\")","objectGroup":"upload"}}'
    
    if ($evalResult -match '"objectId":"([^"]+)"') {
        $objectId = $Matches[1]
        Write-Output "获取到文件输入 objectId: $objectId"
        
        # 上传文件
        $photos = $PhotoPaths | ConvertFrom-Json
        $filesJson = $photos | ForEach-Object { '"' + $_.Replace('\', '\\') + '"' }
        $filesArray = "[" + ($filesJson -join ",") + "]"
        
        $uploadCmd = '{"id":2,"method":"DOM.setFileInputFiles","params":{"objectId":"' + $objectId + '","files":' + $filesArray + '}}'
        $uploadResult = Send-CdpCommand $ws 2 $uploadCmd
        Write-Output "上传结果: $uploadResult"
        Start-Sleep -Seconds 3
    } else {
        Write-Output "WARN: 未找到文件输入元素，可能已在图文模式"
    }
    
    # 3. 填写标题 - 使用原生 value setter
    $titleEscaped = $Title -replace '"', '\"'
    $cmdTitle = '{"id":3,"method":"Runtime.evaluate","params":{"expression":"(function(){var inputs=document.querySelectorAll(\"input\");for(var i=0;i<inputs.length;i++){if(inputs[i].placeholder&&inputs[i].placeholder.indexOf(\"标题\")>=0){var ns=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,\"value\").set;ns.call(inputs[i],\"' + $titleEscaped + '\");inputs[i].dispatchEvent(new Event(\"input\",{bubbles:true}));inputs[i].dispatchEvent(new Event(\"change\",{bubbles:true}));return \"标题已设置: \"+inputs[i].value.substring(0,20);}}return \"未找到标题输入框\";})()"}}'
    $titleResult = Send-CdpCommand $ws 3 $cmdTitle
    Write-Output "标题: $titleResult"
    
    # 4. 填写正文 - 通过 JavaScript 构建字符串避免编码问题
    $cmdBody = '{"id":4,"method":"Runtime.evaluate","params":{"expression":"(function(){var bodyText = ' + (ConvertTo-Json $Body) + ';var divs=document.querySelectorAll(\"[contenteditable=true]\");for(var i=0;i<divs.length;i++){if(divs[i].textContent.trim().length===0||divs[i].textContent.indexOf(\"说点什么\")>=0){divs[i].focus();var sel=window.getSelection();sel.selectAllChildren(divs[i]);document.execCommand(\"insertText\",false,bodyText);return \"正文已设置: \"+divs[i].textContent.substring(0,20);}}return \"未找到正文区域\";})()"}}'
    $bodyResult = Send-CdpCommand $ws 4 $cmdBody
    Write-Output "正文: $bodyResult"
    
    Start-Sleep -Seconds 1
    
    # 5. 发布笔记
    $cmdPublish = '{"id":5,"method":"Runtime.evaluate","params":{"expression":"(function(){var btn=document.querySelector(\"xhs-publish-btn\");if(!btn)return\"未找到发布按钮\";if(typeof btn._onPublish===\"function\"){btn._onPublish();return\"调用_onPublish发布成功\";}return \"_onPublish 不可用,类型=\"+(typeof btn._onPublish);})()"}}'
    $publishResult = Send-CdpCommand $ws 5 $cmdPublish
    Write-Output "发布: $publishResult"
    
    Start-Sleep -Seconds 3
    
    # 6. 检查结果
    $cmdCheck = '{"id":6,"method":"Runtime.evaluate","params":{"expression":"document.location.href"}}'
    $checkResult = Send-CdpCommand $ws 6 $cmdCheck
    Write-Output "最终URL: $checkResult"
    
    $ws.Dispose()
}

Write-Output "=== 小红书发布脚本结束 ==="
