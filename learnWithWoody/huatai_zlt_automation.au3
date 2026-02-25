; huatai_zlt_automation.au3
; 自动化脚本（用于华泰“涨乐财富通”客户端）
; 提供：申购（申购 LOF）与卖出（卖出 LOF）函数模版，以及坐标校准工具
; 说明：GUI 控件 ID 与界面元素位置在不同客户端/分辨率下会不同，请先运行校准模式获取坐标并填入下列配置区域。

Opt("WinTitleMatchMode", 2)

; ====== 配置区（请使用校准工具获取并填写） ======
Global $APP_TITLE = "涨乐财富通" ; 窗口标题（部分版本需调整）
Global $COORD_SEARCH_X = 300, $COORD_SEARCH_Y = 120 ; 搜索框坐标
Global $COORD_SUBSCRIBE_BTN_X = 900, $COORD_SUBSCRIBE_BTN_Y = 200 ; 申购按钮坐标
Global $COORD_SELL_BTN_X = 950, $COORD_SELL_BTN_Y = 200 ; 卖出按钮坐标
Global $COORD_AMOUNT_INPUT_X = 600, $COORD_AMOUNT_INPUT_Y = 420 ; 数量/金额输入框
Global $COORD_CONFIRM_X = 850, $COORD_CONFIRM_Y = 650 ; 确认按钮
Global $COORD_CONFIRM_OK_X = 760, $COORD_CONFIRM_OK_Y = 560 ; 确认弹窗的 OK
; ==================================================

Func _ActivateApp()
    If WinExists($APP_TITLE) Then
        WinActivate($APP_TITLE)
        WinWaitActive($APP_TITLE, "", 5000)
        Sleep(300)
        Return True
    EndIf
    MsgBox(16, "错误", "未检测到窗口：" & $APP_TITLE)
    Return False
EndFunc

Func _Click($x, $y, $clicks = 1)
    MouseMove($x, $y, 0)
    Sleep(100)
    For $i = 1 To $clicks
        MouseClick("left")
        Sleep(150)
    Next
EndFunc

Func SubscribeLOF($fundCode, $amount)
    ; $fundCode: 基金代码或名称字符串
    ; $amount: 申购金额（单位人民币）
    If Not _ActivateApp() Then Return False

    ; 点击搜索框，输入基金代码
    _Click($COORD_SEARCH_X, $COORD_SEARCH_Y)
    Sleep(200)
    Send("^a")
    Sleep(50)
    Send($fundCode)
    Sleep(500)
    Send("{ENTER}") ; 进入基金页面（视客户端而定）
    Sleep(1200)

    ; 点击申购（或场内申购 LOF 的对应按钮）
    _Click($COORD_SUBSCRIBE_BTN_X, $COORD_SUBSCRIBE_BTN_Y)
    Sleep(800)

    ; 输入金额
    _Click($COORD_AMOUNT_INPUT_X, $COORD_AMOUNT_INPUT_Y)
    Sleep(200)
    Send("^a")
    Sleep(50)
    Send($amount)
    Sleep(300)

    ; 确认
    _Click($COORD_CONFIRM_X, $COORD_CONFIRM_Y)
    Sleep(1000)
    ; 弹窗确认
    _Click($COORD_CONFIRM_OK_X, $COORD_CONFIRM_OK_Y)
    Sleep(500)

    Return True
EndFunc

Func SellLOF($fundCode, $shares)
    ; $fundCode: 基金代码或名称
    ; $shares: 卖出份额或金额，按客户端输入方式
    If Not _ActivateApp() Then Return False

    ; 搜索基金
    _Click($COORD_SEARCH_X, $COORD_SEARCH_Y)
    Sleep(200)
    Send("^a")
    Sleep(50)
    Send($fundCode)
    Sleep(500)
    Send("{ENTER}")
    Sleep(1200)

    ; 点击卖出按钮（场内/场外根据坐标调整）
    _Click($COORD_SELL_BTN_X, $COORD_SELL_BTN_Y)
    Sleep(800)

    ; 输入卖出份额/金额
    _Click($COORD_AMOUNT_INPUT_X, $COORD_AMOUNT_INPUT_Y)
    Sleep(200)
    Send("^a")
    Sleep(50)
    Send($shares)
    Sleep(300)

    ; 确认
    _Click($COORD_CONFIRM_X, $COORD_CONFIRM_Y)
    Sleep(1000)
    _Click($COORD_CONFIRM_OK_X, $COORD_CONFIRM_OK_Y)
    Sleep(500)

    Return True
EndFunc

; 校准工具：运行后移动鼠标到目标位置，按回车记录坐标，按 ESC 退出
Func Calibrate()
    MsgBox(64, "校准说明", "将显示一个小窗口。请把鼠标移到目标控件上，然后按回车记录坐标。按 ESC 退出并保存记录到控制台。")
    While 1
        Local $a = InputBox("校准工具", "说明：移动鼠标到目标位置后按回车记录坐标；按 ESC 退出。要继续请按确定。", "", "", -1, -1, 0, 0)
        If @error Then ExitLoop
        Local $pos = MouseGetPos()
        ConsoleWrite("X=" & $pos[0] & ", Y=" & $pos[1] & @CRLF)
        MsgBox(64, "已记录", "已记录坐标：X=" & $pos[0] & " Y=" & $pos[1])
    WEnd
    MsgBox(48, "退出", "校准结束。请将控制台输出的坐标复制到脚本配置区。")
EndFunc

; 简易命令行接口：
; 用法示例：
;   huatai_zlt_automation.au3 subscribe 511880 1000
;   huatai_zlt_automation.au3 sell 511880 100
;   huatai_zlt_automation.au3 calibrate

If $CmdLine[0] = "" Then
    ; 无命令时显示帮助
    MsgBox(64, "huatai_zlt_automation", "Usage:\n  subscribe <fundCode> <amount>\n  sell <fundCode> <shares>\n  calibrate\n\n请先在脚本顶部配置坐标、窗口标题等。")
    Exit
EndIf

Switch $CmdLine[1]
    Case "subscribe"
        If $CmdLine[2] = "" Or $CmdLine[3] = "" Then
            MsgBox(16, "错误", "参数不足：subscribe <fundCode> <amount>")
            Exit
        EndIf
        SubscribeLOF($CmdLine[2], $CmdLine[3])
    Case "sell"
        If $CmdLine[2] = "" Or $CmdLine[3] = "" Then
            MsgBox(16, "错误", "参数不足：sell <fundCode> <shares>")
            Exit
        EndIf
        SellLOF($CmdLine[2], $CmdLine[3])
    Case "calibrate"
        Calibrate()
    Case Else
        MsgBox(48, "未知命令", "命令未识别：" & $CmdLine[1])
EndSwitch
