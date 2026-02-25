; huatai_zlt_full.au3
; 华泰涨乐财富通（ZLT） 自动申购/卖出 LOF 基金 模板
; 基于 yinhe.au3 的控件操作模式改写，保留大量注释并需要在本机校准控件ID/坐标
;
; 使用说明：
; 1) 用 AutoIt3 运行本脚本前，请先打开涨乐财富通客户端并登录。
; 2) 根据你的客户端版本、分辨率，在配置区填写控件 ID 或坐标（注释中说明需要替换的地方）。
; 3) 先运行校准/测试模式，人工确认每一步无误，再在无人值守环境下自动执行。
;
Opt("WinTitleMatchMode", 2)
Global $APP_TITLE = "涨乐财富通" ; 需根据窗口标题调整

; ====== 配置区：请用校准工具或从 yinhe.au3 中查找并替换下面的控件 ID/坐标 ======
; 下面为占位控件名/坐标，必须改成你客户端的真实值
Global $TREE_CTRL = 'SysTreeView321'    ; 主导航树控件
Global $LISTVIEW_CTRL = 'SysListView321' ; 查询结果列表
Global $EDIT_SYMBOL = 'Edit1'           ; 基金/证券代码输入框
Global $EDIT_AMOUNT = 'Edit2'           ; 申购/输入金额输入框
Global $EDIT_PRICE = 'Edit2'            ; 卖出价格输入框（视界面而定）
Global $EDIT_QUANTITY = 'Edit5'         ; 卖出份额输入框
Global $BTN_SUBSCRIBE = 'Button1'       ; 申购按钮
Global $BTN_SELL = 'Button1'            ; 卖出按钮
Global $BTN_CONFIRM = 'Button1'         ; 常见确认按钮
Global $STATIC_FUND_CODE_LABEL = 'Static1' ; 某个用于等待页面加载的静态文本
; ======================================================================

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

Func _CtlSetText($hWnd, $idDebug, $strControl, $strText)
    ; 简单包装，尽量使用 ControlSend 模拟输入以兼容 Afx 控件
    ControlFocus($hWnd, '', $strControl)
    Sleep(80)
    ControlSend($hWnd, '', $strControl, '^a')
    Sleep(80)
    ControlSend($hWnd, '', $strControl, $strText)
    Sleep(150)
EndFunc

Func _CtlClick($hWnd, $idDebug, $strControl)
    ControlClick($hWnd, '', $strControl)
    Sleep(600)
EndFunc

Func _clickTreeItem($hWnd, $idDebug, $level1, $level2 = False)
    ; 以树结构导航到对应菜单项，名称需跟界面一致
    ControlFocus($hWnd, '', $TREE_CTRL)
    ControlTreeView($hWnd, '', $TREE_CTRL, 'Select', $level1)
    Sleep(500)
    If $level2 <> False Then
        ControlTreeView($hWnd, '', $TREE_CTRL, 'Expand', $level1)
        Sleep(400)
        ControlTreeView($hWnd, '', $TREE_CTRL, 'Select', $level1 & '|' & $level2)
        Sleep(700)
    EndIf
    _closeNewDlg($idDebug)
EndFunc

Func _CtlWaitText($hWnd, $idDebug, $strControl, $strText, $timeout = 10)
    Local $t = 0
    While $t < $timeout * 10
        Sleep(100)
        Local $s = ControlGetText($hWnd, '', $strControl)
        If $s == $strText Then Return True
        $t += 1
    WEnd
    Return False
EndFunc

Func _closeNewDlg($idDebug)
    ; 常见弹窗关闭逻辑（可扩展）
    Local $h = WinGetHandle('提示', '')
    If $h <> 0 Then
        ControlClick($h, '', 'Button1')
        Sleep(300)
    EndIf
EndFunc

; ========== 华泰：申购 LOF ==========
Func HuataiOrderLOF($hWnd, $idDebug, $strSymbol, $strAmount)
    ; $strSymbol: 基金代码
    ; $strAmount: 申购金额（字符串或数字）
    If Not _ActivateApp() Then Return False

    ; 导航到交易所/基金申购页面（具体树项名字需根据客户端调整）
    _clickTreeItem($hWnd, $idDebug, '基金业务', '场外申购')
    ; 等待页面加载（以某个静态文本出现为准）
    _CtlWaitText($hWnd, $idDebug, $STATIC_FUND_CODE_LABEL, '基金代码:')

    ; 输入基金代码并查询
    _CtlSetText($hWnd, $idDebug, $EDIT_SYMBOL, $strSymbol)
    Sleep(400)

    ; 某些客户端需要点击“查询/放大镜”按钮，若有请在此添加 ControlClick
    ; ControlClick($hWnd, '', 'ButtonSearch')

    ; 输入申购金额
    _CtlSetText($hWnd, $idDebug, $EDIT_AMOUNT, $strAmount)
    Sleep(300)

    ; 点击申购按钮
    _CtlClick($hWnd, $idDebug, $BTN_SUBSCRIBE)
    Sleep(600)

    ; 处理风险揭示等弹窗（若存在）
    _closeNewDlg($idDebug)

    ; 最后确认
    _CtlClick($hWnd, $idDebug, $BTN_CONFIRM)
    Sleep(800)
    _closeNewDlg($idDebug)

    Return True
EndFunc

; ========== 华泰：卖出 LOF ==========
Func HuataiSellLOF($hWnd, $idDebug, $strSymbol, $strPrice = '', $strQuantity = '')
    ; $strSymbol: 基金代码
    ; $strPrice: 卖出价格（可空，使用系统建议价时留空）
    ; $strQuantity: 卖出数量（可空，若留空脚本会尝试读取可用份额并全部卖出）
    If Not _ActivateApp() Then Return False

    ; 导航到卖出页面
    _clickTreeItem($hWnd, $idDebug, '卖出')
    _CtlWaitText($hWnd, $idDebug, $STATIC_FUND_CODE_LABEL, '股东代码:')

    ; 输入代码
    _CtlSetText($hWnd, $idDebug, $EDIT_SYMBOL, $strSymbol)
    Sleep(300)

    ; 设置价格（如果给定）
    If $strPrice <> '' Then
        _CtlSetText($hWnd, $idDebug, $EDIT_PRICE, $strPrice)
        Sleep(200)
    EndIf

    ; 设置数量：如果未给则尝试读取可用数量并填写
    If $strQuantity == '' Then
        ; 读取可用份额的控件名可能不同，这里使用占位 Static8
        Local $available = ControlGetText($hWnd, '', 'Static8')
        If $available == '' Then
            ; 读取失败，提示并中断
            MsgBox(16, '错误', '未能读取可用份额，请在配置区设置正确的控件ID')
            Return False
        EndIf
        $strQuantity = $available
    EndIf
    _CtlSetText($hWnd, $idDebug, $EDIT_QUANTITY, $strQuantity)
    Sleep(200)

    ; 点击卖出按钮并确认
    _CtlClick($hWnd, $idDebug, $BTN_SELL)
    Sleep(500)
    _CtlClick($hWnd, $idDebug, $BTN_CONFIRM)
    Sleep(600)
    _closeNewDlg($idDebug)

    Return True
EndFunc

; ========== 简易命令行接口：方便本地测试 ==========
; 用法示例（需在 AutoIt 路径执行）：
;   AutoIt3.exe huatai_zlt_full.au3 subscribe 511880 1000
;   AutoIt3.exe huatai_zlt_full.au3 sell 511880 100

If $CmdLine[0] > 0 Then
    If $CmdLine[1] = 'subscribe' Then
        If $CmdLine[2] = '' Or $CmdLine[3] = '' Then
            MsgBox(16, '参数错误', '用法：subscribe <fundCode> <amount>')
            Exit
        EndIf
        _ActivateApp()
        HuataiOrderLOF('', 0, $CmdLine[2], $CmdLine[3])
        Exit
    ElseIf $CmdLine[1] = 'sell' Then
        If $CmdLine[2] = '' Or $CmdLine[3] = '' Then
            MsgBox(16, '参数错误', '用法：sell <fundCode> <quantity>')
            Exit
        EndIf
        _ActivateApp()
        HuataiSellLOF('', 0, $CmdLine[2], '', $CmdLine[3])
        Exit
    ElseIf $CmdLine[1] = 'calibrate' Then
        MsgBox(64, '说明', '请用 AutoIt Window Info 工具 或 yinhe.au3 的校准方法获取正确控件ID/坐标，并替换本脚本顶部配置。')
        Exit
    EndIf
EndIf

; End of file
