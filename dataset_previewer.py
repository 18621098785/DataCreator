import os
import json
import pandas as pd
import logging
from utils import get_log_file, setup_logger, safe_load_json

def list_datasets(root_dir):
    """列出所有可用的数据集
    
    Args:
        root_dir: 主数据目录
        
    Returns:
        datasets: 数据集信息列表，每个元素包含平台、名称、路径、类型等信息
    """
    logger = setup_logger(root_dir, 'dataset_previewer', 'general')
    logger.info("正在扫描数据集目录")
    
    raw_dir = os.path.join(root_dir, 'raw')
    processed_dir = os.path.join(root_dir, 'processed')
    datasets = []
    
    # 确保目录存在
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(processed_dir, exist_ok=True)
    
    # 扫描原始数据集目录
    if os.path.exists(raw_dir):
        try:
            for platform in os.listdir(raw_dir):
                plat_dir = os.path.join(raw_dir, platform)
                if not os.path.isdir(plat_dir):
                    continue
                for ds in os.listdir(plat_dir):
                    ds_path = os.path.join(plat_dir, ds)
                    if os.path.isdir(ds_path):
                        # 获取数据集文件数量和大小
                        size = get_dataset_size(ds_path)
                        file_count = count_dataset_files(ds_path)
                        datasets.append({
                            'platform': platform, 
                            'name': ds, 
                            'path': ds_path, 
                            'type': 'raw',
                            'size': size,
                            'file_count': file_count
                        })
        except Exception as e:
            logger.error(f"扫描原始数据集目录出错: {str(e)}")
    
    # 扫描处理后的数据集目录
    if os.path.exists(processed_dir):
        try:
            for platform in os.listdir(processed_dir):
                plat_dir = os.path.join(processed_dir, platform)
                if not os.path.isdir(plat_dir):
                    continue
                for ds in os.listdir(plat_dir):
                    ds_path = os.path.join(plat_dir, ds)
                    if os.path.isdir(ds_path):
                        # 获取数据集文件数量和大小
                        size = get_dataset_size(ds_path)
                        file_count = count_dataset_files(ds_path)
                        datasets.append({
                            'platform': platform, 
                            'name': ds, 
                            'path': ds_path, 
                            'type': 'processed',
                            'size': size,
                            'file_count': file_count
                        })
        except Exception as e:
            logger.error(f"扫描处理后数据集目录出错: {str(e)}")
    
    logger.info(f"共发现 {len(datasets)} 个数据集")
    return datasets

def get_dataset_size(ds_path):
    """计算数据集目录的总大小
    
    Args:
        ds_path: 数据集目录路径
        
    Returns:
        size: 数据集大小（字节）
    """
    total_size = 0
    for dirpath, dirnames, filenames in os.walk(ds_path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            if os.path.exists(fp):
                total_size += os.path.getsize(fp)
    return total_size

def count_dataset_files(ds_path):
    """计算数据集目录中的文件数量
    
    Args:
        ds_path: 数据集目录路径
        
    Returns:
        count: 文件数量
    """
    count = 0
    for dirpath, dirnames, filenames in os.walk(ds_path):
        count += len(filenames)
    return count

def preview_dataset(ds_path, sample_size=20, page=1):
    """预览数据集内容
    
    Args:
        ds_path: 数据集路径
        sample_size: 每页显示的样本数量
        page: 页码（从1开始）
        
    Returns:
        samples: 样本数据列表
        total_count: 数据集总条目数
    """
    logger = setup_logger(os.path.dirname(os.path.dirname(ds_path)), 'dataset_previewer', 'general')
    logger.info(f"预览数据集: {ds_path}, 页码: {page}, 每页条数: {sample_size}")
    
    # 支持的文件格式和对应的处理函数
    format_handlers = {
        '.json': load_json_dataset,
        '.jsonl': load_jsonl_dataset,
        '.csv': load_csv_dataset
    }
    
    # 查找数据集中的文件
    supported_files = []
    for ext in format_handlers.keys():
        files = [f for f in os.listdir(ds_path) if f.lower().endswith(ext)]
        supported_files.extend([(f, ext) for f in files])
    
    if not supported_files:
        logger.warning(f"未在 {ds_path} 找到支持的数据文件")
        return [], 0
    
    # 优先选择数据文件而不是配置文件
    data_files = []
    config_files = []
    
    for file_name, ext in supported_files:
        if 'config' in file_name.lower() or 'configuration' in file_name.lower():
            config_files.append((file_name, ext))
        else:
            data_files.append((file_name, ext))
    
    # 优先使用数据文件，如果没有数据文件则使用配置文件
    if data_files:
        file_name, ext = data_files[0]
        logger.info(f"选择数据文件: {file_name}")
    else:
        file_name, ext = config_files[0]
        logger.info(f"选择配置文件: {file_name}")
    
    file_path = os.path.join(ds_path, file_name)
    
    try:
        # 调用对应格式的处理函数
        data, total_count = format_handlers[ext](file_path, sample_size, page)
        logger.info(f"成功加载数据: {file_path}, 总条目数: {total_count}")
        return data, total_count
    except Exception as e:
        logger.error(f"预览数据集时出错: {str(e)}")
        return [], 0

def load_json_dataset(file_path, sample_size=20, page=1):
    """加载JSON格式的数据集
    
    Args:
        file_path: JSON文件路径
        sample_size: 每页样本数
        page: 页码
        
    Returns:
        samples: 样本数据
        total_count: 总条目数
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # 确保数据是列表类型
    if not isinstance(data, list):
        if isinstance(data, dict) and any(isinstance(data.get(k), list) for k in data):
            # 如果是字典且包含列表字段，尝试提取第一个列表字段
            for k, v in data.items():
                if isinstance(v, list):
                    data = v
                    break
        else:
            # 如果无法转换为列表，则将整个数据作为单个元素
            data = [data]
    
    total_count = len(data)
    start_idx = (page - 1) * sample_size
    end_idx = min(start_idx + sample_size, total_count)
    
    if start_idx >= total_count:
        return [], total_count
    
    return data[start_idx:end_idx], total_count

def load_jsonl_dataset(file_path, sample_size=20, page=1):
    """加载JSONL格式的数据集
    
    Args:
        file_path: JSONL文件路径
        sample_size: 每页样本数
        page: 页码
        
    Returns:
        samples: 样本数据
        total_count: 总条目数
    """
    # 先计算总行数
    with open(file_path, 'r', encoding='utf-8') as f:
        total_count = sum(1 for _ in f)
    
    # 计算起始位置
    start_idx = (page - 1) * sample_size
    end_idx = min(start_idx + sample_size, total_count)
    
    if start_idx >= total_count:
        return [], total_count
    
    # 读取指定范围的数据
    samples = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for i, line in enumerate(f):
            if i < start_idx:
                continue
            if i >= end_idx:
                break
            try:
                samples.append(json.loads(line.strip()))
            except json.JSONDecodeError:
                # 如果解析错误，添加原始行内容
                samples.append({"error": "JSON解析错误", "content": line.strip()})
    
    return samples, total_count

def load_csv_dataset(file_path, sample_size=20, page=1):
    """加载CSV格式的数据集
    
    Args:
        file_path: CSV文件路径
        sample_size: 每页样本数
        page: 页码
        
    Returns:
        samples: 样本数据
        total_count: 总条目数
    """
    # 读取CSV文件
    df = pd.read_csv(file_path)
    total_count = len(df)
    
    # 计算起始位置
    start_idx = (page - 1) * sample_size
    end_idx = min(start_idx + sample_size, total_count)
    
    if start_idx >= total_count:
        return [], total_count
    
    # 提取指定范围的数据
    samples = df.iloc[start_idx:end_idx].to_dict(orient='records')
    return samples, total_count
