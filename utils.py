import os
import subprocess
import sys
import logging
import psutil
import json
from datetime import datetime

def init_directories(root_dir):
    """初始化应用目录结构
    
    Args:
        root_dir: 主数据集根目录
    """
    try:
        # 主要目录
        subdirs = ['raw', 'temp', 'processed', 'logs']
        for sub in subdirs:
            subdir_path = os.path.join(root_dir, sub)
            os.makedirs(subdir_path, exist_ok=True)
            print(f'目录初始化: {subdir_path}')
        
        # 初始化平台特定的目录
        platforms = ['huggingface', 'modelscope', 'local']
        for platform in platforms:
            platform_dir = os.path.join(root_dir, 'raw', platform)
            os.makedirs(platform_dir, exist_ok=True)
            print(f'平台目录初始化: {platform_dir}')
        
        return True
    except Exception as e:
        print(f"目录初始化失败: {str(e)}")
        return False

def check_and_install_requirements():
    """检查并安装依赖库
    
    如果依赖库未安装，会自动调用pip进行安装
    """
    try:
        # 尝试导入必要的库
        import gradio, huggingface_hub, modelscope, pandas, requests, psutil
        print('所有依赖库已安装')
    except ImportError as e:
        print(f'正在安装缺失的依赖库: {str(e)}')
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-r', 'requirements.txt'])

def format_file_size(size_in_bytes):
    """将字节大小转换为人类可读的格式
    
    Args:
        size_in_bytes: 文件大小（字节）
        
    Returns:
        人类可读的文件大小字符串
    """
    if size_in_bytes < 1024:
        return f"{size_in_bytes} B"
    elif size_in_bytes < 1024 * 1024:
        return f"{size_in_bytes / 1024:.1f} KB"
    elif size_in_bytes < 1024 * 1024 * 1024:
        return f"{size_in_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_in_bytes / (1024 * 1024 * 1024):.2f} GB"


def get_log_file(root_dir, task_type='general'):
    """获取日志文件路径
    
    Args:
        root_dir: 主数据集根目录
        task_type: 日志类型，可选值为 'general', 'download', 'process'
        
    Returns:
        log_file_path: 日志文件的完整路径
    """
    date_str = datetime.now().strftime('%Y-%m-%d')
    log_dir = os.path.join(root_dir, 'logs')
    os.makedirs(log_dir, exist_ok=True)
    return os.path.join(log_dir, f'{task_type}_{date_str}.log')

def setup_logger(root_dir, task_name, task_type='general'):
    """设置logger
    
    Args:
        root_dir: 主数据集根目录
        task_name: 任务名称
        task_type: 日志类型
        
    Returns:
        logger: 配置好的logger对象
    """
    log_file = get_log_file(root_dir, task_type)
    logger = logging.getLogger(task_name)
    
    # 避免重复添加handler
    if not logger.handlers:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        console_handler = logging.StreamHandler()
        
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        file_handler.setFormatter(formatter)
        console_handler.setFormatter(formatter)
        
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)
        logger.setLevel(logging.INFO)
    
    return logger

def check_disk_space(required_mb, path='.'):
    """检查磁盘空间是否足够
    
    Args:
        required_mb: 需要的空间（MB）
        path: 检查的路径
        
    Returns:
        is_sufficient: 空间是否足够
        free_space: 剩余空间（MB）
    """
    disk = psutil.disk_usage(path)
    free_mb = disk.free / (1024 * 1024)  # 转换为MB
    return free_mb > required_mb * 1.2, free_mb  # 需要1.2倍的安全空间

def format_file_size(size_bytes):
    """格式化文件大小显示
    
    Args:
        size_bytes: 文件大小（字节）
        
    Returns:
        formatted_size: 格式化后的大小字符串
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"

def safe_load_json(file_path, default=None, encoding='utf-8'):
    """安全加载JSON文件
    
    Args:
        file_path: JSON文件路径
        default: 加载失败时返回的默认值
        encoding: 文件编码
        
    Returns:
        data: 加载的数据或默认值
    """
    if default is None:
        default = {}
    try:
        with open(file_path, 'r', encoding=encoding) as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError, PermissionError) as e:
        logger = logging.getLogger('utils')
        logger.error(f"加载JSON文件 {file_path} 失败: {str(e)}")
        return default

def safe_save_json(data, file_path, encoding='utf-8', indent=2):
    """安全保存JSON文件
    
    Args:
        data: 要保存的数据
        file_path: 保存路径
        encoding: 文件编码
        indent: JSON缩进
        
    Returns:
        success: 是否保存成功
    """
    try:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, 'w', encoding=encoding) as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
        return True
    except Exception as e:
        logger = logging.getLogger('utils')
        logger.error(f"保存JSON文件 {file_path} 失败: {str(e)}")
        return False

def get_resource_status():
    """获取系统资源状态
    
    Returns:
        status: 包含内存和磁盘使用情况的字典
    """
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage('/')
    cpu_percent = psutil.cpu_percent(interval=0.1)
    
    return {
        'memory_used': format_file_size(mem.used),
        'memory_total': format_file_size(mem.total),
        'memory_percent': mem.percent,
        'disk_used': format_file_size(disk.used),
        'disk_total': format_file_size(disk.total),
        'disk_percent': disk.percent,
        'disk_free': format_file_size(disk.free),
        'cpu_percent': cpu_percent
    }

def generate_unique_id():
    """生成唯一ID
    
    Returns:
        unique_id: 基于时间的唯一标识符
    """
    return datetime.now().strftime('%Y%m%d%H%M%S') + str(hash(datetime.now()))[:5]
