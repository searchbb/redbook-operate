<#
.SYNOPSIS
    通过 Chrome CDP 发布小红书图文笔记（更稳健的版本）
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

function Send-CdpCommand {
    param($ws, $id, $jsonCommand)
    $bytes = [Text.Encoding]::UTF8.GetBytes($jsonCommand)
    $ws.SendAsync([ArraySegment[byte]]::new($bytes), [Net.WebSockets.WebSocketMessageType]::Text, $true, $ct).Wait(5000)
    Start-Sleep -Milliseconds 2000
    for ($i = 0; $i -lt 30; $i++) {
        if ($ws.State -ne 'Open') { break }
        $buf = New-Object byte[] 131072
        $task = $ws.ReceiveAsync([ArraySegment[byte]]::new($buf), $ct)
        $task.Wait(5000)
        if ($task.Result.Count -gt 0) {
            $text = [Text.Encoding]::UTF8.GetString($buf, 0, $task.Result.Count)
            if ($text.Contains("`"id`":$id")) { return $text }
        } else { break }
    }
    return "TIMEOUT"
}

Write-Output "=== 小红书发布脚本 V2 开始 ==="

# 1. 找到发布页标签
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

$wsUrl = $pubTab.webSocketDebuggerUrl

# 2. 连接并操作
$ws = New-Object System.Net.WebSockets.ClientWebSocket
$ws.Options.KeepAliveInterval = [TimeSpan]::FromSeconds(30)
$ws.ConnectAsync([System.Uri]$wsUrl, $ct).Wait(10000)

if ($ws.State -eq 'Open') {
    # 等待页面完全加载
    Start-Sleep -Seconds 3

    # 2a. 上传照片
    Write-Output "--- 步骤2a: 上传照片 ---"
    # 获取文件输入元素的 objectId
    $evalResult = Send-CdpCommand $ws 1 '{"id":1,"method":"Runtime.evaluate","params":{"expression":"(function(){var el=document.querySelector(\"input[type=file]\");return el ? {found:true} : {found:false};})()","objectGroup":"upload","returnByValue":true}}'
    Write-Output "查找文件输入: $evalResult"

    # 先获取 document 再 querySelector 以获得 objectId
    $docResult = Send-CdpCommand $ws 2 '{"id":2,"method":"Runtime.evaluate","params":{"expression":"document","objectGroup":"upload"}}'
    Write-Output "获取document: success=$($docResult.Length -gt 0)"

    # 用另一种方式获取文件输入元素
    $fileInputResult = Send-CdpCommand $ws 3 '{"id":3,"method":"Runtime.evaluate","params":{"expression":"document.querySelector(\"input[type=file]\")","objectGroup":"upload"}}'
    Write-Output "文件输入结果: $fileInputResult"

    # 解析 objectId
    $objectId = ""
    if ($fileInputResult -match '"objectId":"([^"]+)"') {
        $objectId = $Matches[1]
        Write-Output "获取到文件输入 objectId: $objectId"
    } else {
        Write-Output "WARN: 未找到objectId，尝试从 document 获取"
        # 备用: 尝试用 DOM.getDocument
    }

    if ($objectId -ne "") {
        $photos = $PhotoPaths | ConvertFrom-Json
        $filesJson = $photos | ForEach-Object { '"' + $_.Replace('\', '\\') + '"' }
        $filesArray = "[" + ($filesJson -join ",") + "]"
        $uploadCmd = '{"id":4,"method":"DOM.setFileInputFiles","params":{"objectId":"' + $objectId + '","files":' + $filesArray + '}}'
        $uploadResult = Send-CdpCommand $ws 4 $uploadCmd
        Write-Output "上传结果: $uploadResult"
        Start-Sleep -Seconds 4
    } else {
        Write-Output "尝试通过JS点击上传按钮..."
        $clickUpload = Send-CdpCommand $ws 5 '{"id":5,"method":"Runtime.evaluate","params":{"expression":"(function(){var btns=document.querySelectorAll(\"div.upload-btn,div.upload-area,button\");for(var b of btns){if(b.textContent.includes(\"上传\")||b.textContent.includes(\"\u56fe\u7247\")){b.click();return \"clicked: \"+b.textContent;}return \"no upload btn\";})()","objectGroup":"upload"}}'
        Write-Output "点击上传: $clickUpload"
        Start-Sleep -Seconds 3
    }

    # 2b. 填写标题 - 尝试多种方式
    Write-Output "--- 步骤2b: 填写标题 ---"
    $titleEscaped = $Title -replace '"', '\"'
    $titleJs = '(function(){var inputs=document.querySelectorAll("input");for(var i=0;i<inputs.length;i++){var p=inputs[i].placeholder||"";if(p.indexOf("\u6807\u9898")>=0||p.indexOf("\u8f93\u5165\u6807\u9898")>=0||p.indexOf("title")>=0||p.indexOf("Title")>=0){var ns=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,"value").set;ns.call(inputs[i],"' + $titleEscaped + '");inputs[i].dispatchEvent(new Event("input",{bubbles:true}));inputs[i].dispatchEvent(new Event("change",{bubbles:true}));return "done: "+p;}}return "not found, checking all inputs: "+inputs.length;})()'
    $cmdTitle = '{"id":6,"method":"Runtime.evaluate","params":{"expression":"' + $titleJs + '"}}'
    $titleResult = Send-CdpCommand $ws 6 $cmdTitle
    Write-Output "标题结果: $titleResult"

    # 2c. 填写正文
    Write-Output "--- 步骤2c: 填写正文 ---"
    $bodyJson = $Body | ConvertTo-Json
    $cmdBody = '{"id":7,"method":"Runtime.evaluate","params":{"expression":"(function(){var bodyText = ' + $bodyJson + ';var divs=document.querySelectorAll(\"[contenteditable=true]\");for(var i=0;i<divs.length;i++){if(divs[i].textContent.trim().length===0||divs[i].textContent.indexOf(\"\u8bf4\u70b9\u4ec0\u4e48\")>=0){divs[i].focus();var sel=window.getSelection();sel.selectAllChildren(divs[i]);document.execCommand(\"insertText\",false,bodyText);return \"正文已设置: len=\"+bodyText.length;}}return \"未找到正文区域, divs:\"+divs.length;})()"}}'
    $bodyResult = Send-CdpCommand $ws 7 $cmdBody
    Write-Output "正文结果: $bodyResult"

    Start-Sleep -Seconds 2

    # 2d. 发布
    Write-Output "--- 步骤2d: 发布 ---"
    $cmdPublish = '{"id":8,"method":"Runtime.evaluate","params":{"expression":"(function(){var btn=document.querySelector(\"xhs-publish-btn\");if(!btn)return\"not found xhs-publish-btn\";if(typeof btn._onPublish===\"function\"){btn._onPublish();return\"published via _onPublish\";}return \"_onPublish type=\"+(typeof btn._onPublish);})()"}}'
    $publishResult = Send-CdpCommand $ws 8 $cmdPublish
    Write-Output "发布结果: $publishResult"

    Start-Sleep -Seconds 5

    # 2e. 检查结果
    $cmdCheck = '{"id":9,"method":"Runtime.evaluate","params":{"expression":"document.location.href"}}'
    $checkResult = Send-CdpCommand $ws 9 $cmdCheck
    Write-Output "最终URL: $checkResult"

    $ws.Dispose()
}

Write-Output "=== 小红书发布脚本 V2 结束 ==="
