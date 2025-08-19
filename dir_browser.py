"""
注意：此模块已不再使用，保留仅作参考。
现在使用tkinter的原生文件选择对话框来选择目录。
"""

import os
import pandas as pd
from utils import format_file_size

def get_directory_contents(path):
    """获取指定目录的内容
    
    Args:
        path: 要查看的目录路径
        
    Returns:
        df: 包含目录内容的DataFrame
        path: 当前路径
    """
    try:
        entries = []
        
        # 添加上级目录项
        parent_path = os.path.dirname(path)
        if parent_path != path:  # 确保我们不在根目录
            entries.append([".. (上级目录)", "目录", ""])
        
        # 列出目录内容
        for entry in os.listdir(path):
            try:
                full_path = os.path.join(path, entry)
                if os.path.isdir(full_path):
                    entries.append([entry, "目录", ""])
                else:
                    # 对于文件，显示大小
                    try:
                        size = os.path.getsize(full_path)
                        size_str = format_file_size(size)
                    except Exception:
                        size_str = "未知"
                    entries.append([entry, "文件", size_str])
            except Exception:
                # 忽略无法访问的项
                continue
        
        # 对目录和文件分别排序
        directories = [e for e in entries if e[1] == "目录" and e[0] != ".. (上级目录)"]
        files = [e for e in entries if e[1] == "文件"]
        parent_dir = [e for e in entries if e[0] == ".. (上级目录)"]
        
        directories.sort(key=lambda x: x[0].lower())
        files.sort(key=lambda x: x[0].lower())
        
        # 组合排序后的结果：上级目录在最前面，然后是所有目录，最后是文件
        sorted_entries = parent_dir + directories + files
        
        # 创建DataFrame
        df = pd.DataFrame(sorted_entries, columns=["名称", "类型", "大小"])
        
        return df, path
    except Exception as e:
        print(f"目录浏览错误: {str(e)}")
        # 创建一个错误信息DataFrame
        return pd.DataFrame([["错误: " + str(e), "", ""]], columns=["名称", "类型", "大小"]), path

def navigate_to_parent(current_path):
    """导航到上级目录
    
    Args:
        current_path: 当前目录路径
        
    Returns:
        df: 上级目录内容
        parent_path: 上级目录路径
    """
    parent_path = os.path.dirname(current_path)
    df, _ = get_directory_contents(parent_path)
    return df, parent_path

def navigate_to_home():
    """导航到用户主目录
    
    Returns:
        df: 主目录内容
        home_path: 主目录路径
    """
    home_path = os.path.expanduser("~")
    df, _ = get_directory_contents(home_path)
    return df, home_path

def refresh_directory(current_path):
    """刷新当前目录内容
    
    Args:
        current_path: 当前目录路径
        
    Returns:
        df: 刷新后的目录内容
        current_path: 当前目录路径
    """
    df, _ = get_directory_contents(current_path)
    return df, current_path

def directory_click_handler(evt, contents, current_path):
    """处理目录项点击事件
    
    Args:
        evt: 点击事件数据
        contents: 当前目录内容DataFrame
        current_path: 当前目录路径
        
    Returns:
        df: 新目录内容
        new_path: 新目录路径
    """
    try:
        # 获取点击的行索引
        row_index = evt.index
        if isinstance(row_index, tuple) and len(row_index) > 0:
            row_index = row_index[0]  # 如果是元组，取第一个元素
        
        # 从DataFrame中获取选中的行
        selected_row = contents.iloc[row_index].tolist()
        
        entry_name = selected_row[0]
        entry_type = selected_row[1]
        
        # 如果点击的是目录，则导航到该目录
        if entry_type == "目录":
            if entry_name == ".. (上级目录)":
                new_path = os.path.dirname(current_path)
            else:
                new_path = os.path.join(current_path, entry_name)
            
            # 获取新目录的内容
            df, _ = get_directory_contents(new_path)
            return df, new_path
        
        # 如果点击的是文件，不做任何操作
        return contents, current_path
    except Exception as e:
        print(f"目录点击错误: {str(e)}")
        return contents, current_path
