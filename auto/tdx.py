from pywinauto import Application
from pywinauto.findwindows import find_windows

def tdx_auto():
    """
    查找通达信窗口并显示：
    1. 主窗口
    2. 所有可见的第一级子窗口
    3. 如果是TreeView控件，继续显示其下一级子窗口
    """
    try:
        # 查找通达信窗口
        window_handles = find_windows(title_re=".*通达信网上交易V3.*")
        
        if not window_handles:
            print("未找到通达信窗口")
            return None
            
        # 连接到主窗口
        app = Application().connect(handle=window_handles[0])
        main_window = app.window(handle=window_handles[0])
        
        # 输出主窗口信息
        print(f"主窗口: {main_window.window_text()}")
        
        # 输出可见的第一级子控件
        print("\n可见的第一级子窗口/控件:")
        try:
            children = main_window.children()
            visible_children = []
            
            for i, child in enumerate(children):
                if child.is_visible():
                    visible_children.append((i, child))
            
            if visible_children:
                for index, child in visible_children:
                    text = child.window_text()
                    class_name = child.friendly_class_name()
                    
                    if text:
                        print(f"  [{index}] {class_name}: '{text}'")
                    else:
                        print(f"  [{index}] {class_name}")
                    
                    # 如果是TreeView控件，显示其子窗口
                    if class_name == "TreeView":
                        print(f"    正在获取TreeView的子控件...")
                        show_treeview_children(child)
                        
                print(f"\n  总计: {len(visible_children)} 个可见子控件")
            else:
                print("  无可见子控件")
                
        except Exception as e:
            print(f"  获取子控件出错: {str(e)}")
        
        return main_window
        
    except Exception as e:
        print(f"错误: {str(e)}")
        return None

def show_treeview_children(treeview_control):
    """显示TreeView控件的子控件"""
    try:
        # 获取TreeView的所有子控件
        tree_children = treeview_control.children()
        
        if not tree_children:
            print("    该TreeView没有子控件")
            return
            
        print(f"    发现 {len(tree_children)} 个TreeView子控件:")
        
        # 显示TreeView的子控件
        for j, tree_child in enumerate(tree_children):
            child_text = tree_child.window_text()
            child_class = tree_child.friendly_class_name()
            
            if child_text:
                print(f"      [{j}] {child_class}: '{child_text}'")
            else:
                print(f"      [{j}] {child_class}")
                
            # 如果需要，可以继续显示TreeView子控件的子控件
            # if child_class == "TreeViewItem":
            #     show_treeitem_children(tree_child)
                
    except Exception as e:
        print(f"    获取TreeView子控件出错: {str(e)}")

def show_treeitem_children(treeitem_control):
    """显示TreeViewItem的子控件（如果需要更深的层级）"""
    try:
        item_children = treeitem_control.children()
        if item_children:
            for k, item_child in enumerate(item_children):
                text = item_child.window_text()
                print(f"        [{k}] {item_child.friendly_class_name()}: '{text}'")
    except:
        pass

