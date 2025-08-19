import os
import threading
import requests
import logging
import time
import psutil
import shutil
import json
from huggingface_hub import snapshot_download
from utils import get_log_file, setup_logger, check_disk_space, format_file_size, generate_unique_id

# ModelScope导入方式改变，使用更灵活的导入方法
try:
    from modelscope.hub.api import HubApi
    from modelscope.hub.snapshot_download import snapshot_download as ms_snapshot_download
    # 暂时跳过 MsDataset 的导入，因为它依赖的 datasets 版本可能不兼容
    # from modelscope.msdatasets import MsDataset
    MODELSCOPE_AVAILABLE = True
except ImportError:
    MODELSCOPE_AVAILABLE = False

class DownloadTask(threading.Thread):
    """数据集下载任务线程类
    
    处理单个数据集的下载过程，支持多次重试和进度回调
    """
    def __init__(self, platform, dataset_name, download_url, save_dir, auth_token=None, retry=3, retry_interval=5, progress_callback=None):
        super().__init__()
        self.platform = platform
        self.dataset_name = dataset_name
        self.download_url = download_url
        self.save_dir = save_dir
        self.auth_token = auth_token
        self.retry = retry
        self.retry_interval = retry_interval
        self.progress_callback = progress_callback
        self.status = 'pending'
        self.error = None
        self.progress = 0
        self.task_id = generate_unique_id()

    def run(self):
        """执行下载任务
        
        下载过程中会记录日志，更新进度，并在完成时回调通知
        """
        # 从save_dir推断出根目录路径
        path_parts = self.save_dir.split(os.sep)
        
        # 判断是否是自定义目录（不包含标准结构）
        if 'raw' in path_parts and len(path_parts) > path_parts.index('raw') + 1:
            # 标准目录结构: /path/to/dir/raw/platform/dataset
            try:
                raw_index = path_parts.index('raw')
                # 根目录是raw目录的父目录
                log_dir_base = os.sep.join(path_parts[:raw_index])
                # 在项目目录下创建logs目录
                log_dir = os.path.join(log_dir_base, 'logs')
                os.makedirs(log_dir, exist_ok=True)
            except ValueError:
                # 防御性编程，虽然前面已经检查过了
                log_dir_base = os.path.dirname(os.path.dirname(self.save_dir))
                log_dir = os.path.join(log_dir_base, 'logs')
                os.makedirs(log_dir, exist_ok=True)
        else:
            # 自定义目录结构: /custom/path/dataset
            # 日志放在项目目录的logs文件夹中，不污染用户的自定义目录
            project_dir = os.path.dirname(os.path.abspath(__file__))
            log_dir_base = project_dir
            log_dir = os.path.join(log_dir_base, 'logs')
            os.makedirs(log_dir, exist_ok=True)
        
        logger = setup_logger(log_dir_base, f'download_{self.dataset_name.replace("/", "_")}', 'download')
        logger.info(f'开始下载数据集: {self.dataset_name} 到 {self.save_dir}')
        
        # 更新初始进度
        if self.progress_callback:
            self.progress_callback(self.task_id, 0, 'starting', None)
        
        try:
            # 检查磁盘空间
            estimated_size_mb = 1000  # 默认估计大小1GB
            is_space_sufficient, free_space = check_disk_space(estimated_size_mb, self.save_dir)
            if not is_space_sufficient:
                self.status = 'failed'
                self.error = f'磁盘空间不足，需要至少 {estimated_size_mb*1.2}MB，当前可用 {free_space}MB'
                logger.error(self.error)
                if self.progress_callback:
                    self.progress_callback(self.task_id, 0, self.status, self.error)
                return
                
            # 创建保存目录（包括所有父目录）
            try:
                # 直接创建完整的目录路径，包括所有父目录
                os.makedirs(self.save_dir, exist_ok=True)
                
                # 获取目录结构用于日志
                dir_parts = self.save_dir.split(os.sep)
                if 'raw' in dir_parts and len(dir_parts) >= dir_parts.index('raw') + 3:
                    platform_dir = os.path.dirname(self.save_dir)
                    raw_dir = os.path.dirname(platform_dir)
                    root_dir = os.path.dirname(raw_dir)
                    logger.info(f"已创建目录结构: root={root_dir}, raw={raw_dir}, platform={platform_dir}, dataset={self.save_dir}")
                else:
                    logger.info(f"已创建自定义目录结构: {self.save_dir}")
            except Exception as dir_error:
                logger.error(f"创建目录失败: {str(dir_error)}")
                self.status = 'failed'
                self.error = f'创建目录失败: {str(dir_error)}'
                if self.progress_callback:
                    self.progress_callback(self.task_id, 0, self.status, self.error)
                return
                
            for attempt in range(self.retry):
                try:
                    if self.platform == 'huggingface':
                        # 先验证数据集是否存在
                        try:
                            from huggingface_hub import HfApi
                            api = HfApi()
                            
                            # 检查数据集是否存在
                            try:
                                # 尝试获取数据集信息
                                dataset_info = api.dataset_info(self.dataset_name, token=self.auth_token)
                                logger.info(f"找到数据集: {self.dataset_name}, 类型: {dataset_info.tags}")
                                # 更新进度
                                self.progress = 10
                                if self.progress_callback:
                                    self.progress_callback(self.task_id, 10, 'found_dataset', f"找到数据集: {self.dataset_name}")
                            except Exception as e:
                                # 尝试查找模型仓库
                                try:
                                    model_info = api.model_info(self.dataset_name, token=self.auth_token)
                                    logger.info(f"找到模型: {self.dataset_name}, 类型: {model_info.tags}")
                                    # 更新进度
                                    self.progress = 10
                                    if self.progress_callback:
                                        self.progress_callback(self.task_id, 10, 'found_model', f"找到模型: {self.dataset_name}")
                                except:
                                    # 如果都找不到，则可能不存在或没有权限
                                    raise ValueError(f"在Hugging Face Hub上找不到'{self.dataset_name}'数据集或模型。请检查名称是否正确，格式应为'用户名/仓库名'。")
                        except ImportError:
                            logger.warning("无法导入HfApi进行预检查，将直接尝试下载")
                        
                        # 开始下载
                        logger.info(f"开始从Hugging Face下载: {self.dataset_name}")
                        # 更新进度
                        self.progress = 20
                        if self.progress_callback:
                            self.progress_callback(self.task_id, 20, 'downloading', None)
                            
                        # 创建自定义进度回调
                        def download_progress_callback(progress):
                            # progress是0-100的浮点数
                            # 映射为20-90的范围，留出前后余量
                            self.progress = 20 + int(progress * 0.7)
                            if self.progress_callback:
                                self.progress_callback(self.task_id, self.progress, 'downloading', None)
                                
                        snapshot_download(
                            repo_id=self.dataset_name, 
                            local_dir=self.save_dir, 
                            token=self.auth_token, 
                            resume_download=True
                        )
                        # 下载完成后更新进度
                        self.progress = 95
                        if self.progress_callback:
                            self.progress_callback(self.task_id, 95, 'finalizing', None)
                            
                    elif self.platform == 'modelscope':
                        # 检查ModelScope是否可用
                        if not MODELSCOPE_AVAILABLE:
                            raise ImportError("ModelScope库未正确安装，请运行 'pip install modelscope>=1.9.5'")
                        
                        # 验证ModelScope下载方法
                        logger.info("使用ModelScope下载数据集...")
                        # 更新进度
                        self.progress = 10
                        if self.progress_callback:
                            self.progress_callback(self.task_id, 10, 'checking', "正在验证ModelScope环境")
                        
                        try:
                            # 检查模型名称格式
                            if '/' not in self.dataset_name:
                                raise ValueError(f"ModelScope数据集/模型名称必须是'命名空间/名称'格式，例如'pai/DistilQwen_100k'")
                                
                            # 尝试解析URL，用于获取真实的数据集名称
                            dataset_name_to_use = self.dataset_name
                            if self.download_url and '/models/' in self.download_url:
                                # 从URL中提取数据集名称 (例如 https://www.modelscope.cn/models/pai/DistilQwen_100k)
                                url_parts = self.download_url.split('/models/')
                                if len(url_parts) > 1 and url_parts[1]:
                                    dataset_name_to_use = url_parts[1]
                                    logger.info(f"从下载URL中提取数据集名称: {dataset_name_to_use}")
                                
                            # 更新进度
                            self.progress = 20
                            if self.progress_callback:
                                self.progress_callback(self.task_id, 20, 'downloading', f"正在使用ModelScope API下载: {dataset_name_to_use}")
                                
                            # 使用新版ModelScope API，直接下载到目标目录
                            # 检查是否是数据集下载
                            is_dataset = self.download_url and '/datasets/' in self.download_url
                            
                            if is_dataset:
                                logger.info(f"尝试下载ModelScope数据集: {dataset_name_to_use}")
                                # 使用MsDataset.load()下载数据集（如果可用）
                                try:
                                    # 首先检查是否可以导入 MsDataset
                                    try:
                                        from modelscope.msdatasets import MsDataset
                                        logger.info(f"使用MsDataset.load()下载数据集")
                                        
                                        # 更新进度
                                        self.progress = 30
                                        if self.progress_callback:
                                            self.progress_callback(self.task_id, 30, 'downloading', f"正在加载数据集: {dataset_name_to_use}")
                                        
                                        # 加载数据集
                                        dataset = MsDataset.load(dataset_name_to_use)
                                        
                                        # 更新进度
                                        self.progress = 50
                                        if self.progress_callback:
                                            self.progress_callback(self.task_id, 50, 'downloading', f"正在保存数据集到本地")
                                        
                                        # 将数据集保存为文件
                                        import json
                                        
                                        # 确保目标目录存在
                                        os.makedirs(self.save_dir, exist_ok=True)
                                        
                                        # 获取数据集的所有分割（如train, test, validation等）
                                        splits = list(dataset.keys()) if hasattr(dataset, 'keys') else ['train']
                                        
                                        for split_name in splits:
                                            split_data = dataset[split_name] if split_name in dataset else dataset
                                            
                                            # 将数据保存为JSONL格式
                                            output_file = os.path.join(self.save_dir, f"{split_name}.jsonl")
                                            
                                            with open(output_file, 'w', encoding='utf-8') as f:
                                                for item in split_data:
                                                    f.write(json.dumps(item, ensure_ascii=False) + '\n')
                                            
                                            logger.info(f"已保存 {split_name} 分割到: {output_file}")
                                        
                                        # 完成
                                        self.progress = 100
                                        if self.progress_callback:
                                            self.progress_callback(self.task_id, 100, 'completed', f"数据集下载完成")
                                        
                                        logger.info(f"ModelScope数据集下载完成: {self.save_dir}")
                                        return
                                        
                                    except ImportError as import_error:
                                        logger.warning(f"MsDataset 不可用，跳过此方法: {str(import_error)}")
                                        # 继续尝试其他方法
                                        pass
                                    
                                except Exception as dataset_error:
                                    logger.error(f"使用MsDataset.load()下载失败: {str(dataset_error)}")
                                    # 如果MsDataset失败，继续尝试其他方法
                                    pass
                            else:
                                logger.info(f"尝试下载ModelScope模型: {dataset_name_to_use}")
                            
                            # 如果不是数据集或MsDataset失败，使用snapshot_download
                            try:
                                # 创建一个临时目录用于下载
                                temp_download_dir = os.path.join(os.path.dirname(self.save_dir), 'temp_download')
                                os.makedirs(temp_download_dir, exist_ok=True)
                                
                                # 根据类型使用不同的下载参数
                                if is_dataset:
                                    # 对于数据集，添加额外的参数
                                    model_path = ms_snapshot_download(
                                        dataset_name_to_use,
                                        cache_dir=temp_download_dir,
                                        revision='master'  # 数据集通常使用master分支
                                    )
                                else:
                                    # 对于模型
                                    model_path = ms_snapshot_download(
                                        dataset_name_to_use,
                                        cache_dir=temp_download_dir,
                                        revision=None
                                    )
                                
                                logger.info(f"ModelScope下载到临时位置: {model_path}")
                                
                                # 将下载的内容移动到目标目录
                                if os.path.exists(model_path) and model_path != self.save_dir:
                                    # 清空目标目录（如果存在）
                                    if os.path.exists(self.save_dir):
                                        shutil.rmtree(self.save_dir)
                                    
                                    # 移动文件到目标位置
                                    shutil.move(model_path, self.save_dir)
                                    
                                    # 清理临时目录
                                    if os.path.exists(temp_download_dir):
                                        shutil.rmtree(temp_download_dir)
                                    
                                    logger.info(f"已将下载的模型移动到: {self.save_dir}")
                                else:
                                    logger.info(f"ModelScope下载完成: {model_path}")
                                    
                            except Exception as download_error:
                                logger.error(f"ModelScope snapshot_download失败: {str(download_error)}")
                                # 清理可能的临时目录
                                temp_download_dir = os.path.join(os.path.dirname(self.save_dir), 'temp_download')
                                if os.path.exists(temp_download_dir):
                                    shutil.rmtree(temp_download_dir)
                                raise download_error
                        except Exception as e:
                            error_msg = str(e)
                            logger.error(f"使用ModelScope snapshot_download失败: {error_msg}")
                            
                            # 对404错误提供更好的提示
                            if "404" in error_msg or "not exists" in error_msg:
                                logger.error(f"数据集/模型 '{dataset_name_to_use}' 不存在，请检查:")
                                logger.error("1. 名称是否正确拼写")
                                logger.error("2. 是否为私有仓库（需要认证令牌）")
                                logger.error("3. 仓库是否已被删除或移动")
                                if self.download_url:
                                    logger.error(f"4. 原始URL: {self.download_url}")
                            
                            # 尝试使用ModelScope REST API手动下载
                            try:
                                logger.info("尝试使用ModelScope REST API下载...")
                                
                                # 检查模型名称格式
                                if '/' not in self.dataset_name:
                                    raise ValueError(f"ModelScope数据集/模型名称必须是'命名空间/名称'格式，例如'pai/DistilQwen_100k'")
                                
                                # 尝试解析URL，用于获取真实的数据集名称
                                dataset_name_to_use = self.dataset_name
                                if self.download_url and '/models/' in self.download_url:
                                    # 从URL中提取数据集名称
                                    url_parts = self.download_url.split('/models/')
                                    if len(url_parts) > 1 and url_parts[1]:
                                        dataset_name_to_use = url_parts[1]
                                        logger.info(f"从下载URL中提取数据集名称: {dataset_name_to_use}")
                                
                                # 根据原始URL类型选择正确的API端点
                                is_dataset = self.download_url and '/datasets/' in self.download_url
                                if is_dataset:
                                    api_base = "datasets"
                                    logger.info(f"检测到数据集URL，使用数据集API")
                                else:
                                    api_base = "models"
                                    logger.info(f"检测到模型URL，使用模型API")
                                
                                # 构建API请求
                                api_url = f"https://modelscope.cn/api/v1/{api_base}/{dataset_name_to_use}/repo?Revision=master&FilePath="
                                headers = {}
                                if self.auth_token:
                                    headers["Authorization"] = f"Bearer {self.auth_token}"
                                
                                # 获取仓库信息
                                logger.info(f"请求API: {api_url}")
                                response = requests.get(api_url, headers=headers)
                                if response.status_code != 200:
                                    raise ValueError(f"无法获取模型信息，状态码: {response.status_code}, 响应: {response.text}")
                                
                                # 创建保存目录
                                os.makedirs(self.save_dir, exist_ok=True)
                                
                                # 下载并保存模型文件
                                repo_data = response.json().get("Data", {})
                                files = repo_data.get("Files", [])
                                
                                if not files:
                                    raise ValueError("未找到可下载的文件")
                                
                                # 更新进度    
                                self.progress = 40
                                if self.progress_callback:
                                    self.progress_callback(self.task_id, 40, 'downloading_files', None)
                                
                                total_files = len(files)
                                for idx, file_info in enumerate(files):
                                    file_path = file_info.get("Path", "")
                                    if not file_path:
                                        continue
                                    
                                    # 更新进度 - 从40%到90%，根据文件下载进度
                                    progress = 40 + int((idx / total_files) * 50)
                                    self.progress = progress
                                    if self.progress_callback:
                                        self.progress_callback(self.task_id, progress, 'downloading_file', f"文件 {idx+1}/{total_files}: {file_path}")
                                        
                                    # 构建文件下载URL - 使用相同的API类型
                                    file_url = f"https://modelscope.cn/api/v1/{api_base}/{dataset_name_to_use}/repo?Revision=master&FilePath={file_path}"
                                    
                                    # 下载文件
                                    file_response = requests.get(file_url, headers=headers)
                                    if file_response.status_code != 200:
                                        logger.warning(f"下载文件 {file_path} 失败: {file_response.status_code}")
                                        continue
                                        
                                    # 保存文件
                                    save_path = os.path.join(self.save_dir, file_path)
                                    # 确保目录存在
                                    os.makedirs(os.path.dirname(save_path), exist_ok=True)
                                    
                                    with open(save_path, "wb") as f:
                                        f.write(file_response.content)
                                        
                                    logger.info(f"已下载文件: {file_path}")
                                    
                                # 更新进度 - 完成文件下载
                                self.progress = 90
                                if self.progress_callback:
                                    self.progress_callback(self.task_id, 90, 'finalizing', "所有文件下载完成，正在完成处理")
                            except Exception as inner_e:
                                logger.error(f"使用ModelScope REST API下载失败: {str(inner_e)}")
                                raise
                    else:
                        raise ValueError(f'不支持的平台: {self.platform}，目前仅支持huggingface和modelscope')
                    
                    # 下载成功，更新状态
                    self.status = 'success'
                    self.progress = 100
                    logger.info(f'{self.dataset_name} 下载完成: {self.save_dir}')
                    if self.progress_callback:
                        self.progress_callback(self.task_id, 100, 'success', None)
                    break
                except Exception as e:
                    error_msg = f'下载失败 (尝试 {attempt+1}/{self.retry}): {str(e)}'
                    logger.error(error_msg)
                    self.status = 'retrying' if attempt < self.retry-1 else 'failed'
                    self.error = str(e)
                    self.progress = 0  # 重置进度
                    if self.progress_callback:
                        self.progress_callback(self.task_id, self.progress, self.status, error_msg)
                    if attempt < self.retry-1:
                        logger.info(f'等待 {self.retry_interval} 秒后重试...')
                        time.sleep(self.retry_interval)
        except Exception as e:
            self.status = 'failed'
            self.error = str(e)
            logger.error(f'下载过程发生未预期错误: {e}')
            if self.progress_callback:
                self.progress_callback(self.task_id, self.progress, 'failed', str(e))
        
        logger.info(f'下载任务 {self.dataset_name} 结束，状态: {self.status}')

def download_dataset(platform, dataset_name, download_url, root_dir, auth_token=None, retry=3, retry_interval=5, progress_callback=None):
    """启动数据集下载线程并返回线程对象
    
    Args:
        platform: 平台名称 (huggingface 或 modelscope)
        dataset_name: 数据集名称，对于ModelScope平台可选
        download_url: 下载URL，对于ModelScope平台必需
        root_dir: 项目根目录或自定义下载目录
        auth_token: 可选的API令牌
        retry: 重试次数
        retry_interval: 重试间隔（秒）
        progress_callback: 进度回调函数
        
    Returns:
        下载线程对象
    """
    # 获取当前脚本所在目录（项目目录）
    project_dir = os.path.dirname(os.path.abspath(__file__))
    
    # 判断是否为自定义目录：如果root_dir不是项目目录，则为自定义目录
    try:
        is_custom_dir = not os.path.samefile(root_dir, project_dir)
    except (OSError, FileNotFoundError):
        # 如果路径不存在或无法比较，通过路径字符串判断
        is_custom_dir = os.path.abspath(root_dir) != os.path.abspath(project_dir)
    
    print(f"DEBUG: project_dir={project_dir}, root_dir={root_dir}, is_custom_dir={is_custom_dir}")
    
    # 确保目录结构存在
    try:
        if is_custom_dir:
            # 自定义目录：只创建指定目录，不创建任何额外的子目录结构
            os.makedirs(root_dir, exist_ok=True)
            # 完全不创建logs、processed、raw、temp等目录
        else:
            # 项目目录：使用标准结构
            raw_dir = os.path.join(root_dir, 'raw')
            os.makedirs(raw_dir, exist_ok=True)
            
            # 创建平台子目录
            platform_dir = os.path.join(raw_dir, platform)
            os.makedirs(platform_dir, exist_ok=True)
            
            # 确保logs目录也存在
            logs_dir = os.path.join(root_dir, 'logs')
            os.makedirs(logs_dir, exist_ok=True)
    except Exception as e:
        print(f"创建目录结构失败: {str(e)}")
    
    # 确定数据集名称和保存目录
    if not dataset_name:
        # 如果没有提供数据集名称，从URL中提取或生成一个唯一ID
        if download_url and '/models/' in download_url:
            url_parts = download_url.split('/models/')
            if len(url_parts) > 1 and url_parts[1]:
                extracted_name = url_parts[1]
                if '/' in extracted_name:
                    dataset_name = extracted_name
                else:
                    # URL格式不符合预期，生成唯一ID
                    import hashlib
                    hash_value = hashlib.md5(download_url.encode()).hexdigest()[:8]
                    dataset_name = f"auto_downloaded_{hash_value}"
        else:
            # 没有提供数据集名称也没有URL，生成唯一ID
            import hashlib
            import uuid
            random_id = str(uuid.uuid4())
            hash_value = hashlib.md5(random_id.encode()).hexdigest()[:8]
            dataset_name = f"auto_downloaded_{hash_value}"
    
    # 确定保存目录
    if is_custom_dir:
        # 自定义目录模式: 直接在提供的目录下创建数据集目录
        safe_dataset_name = dataset_name.replace('/', '_')  # 将斜杠替换为下划线以避免路径问题
        save_dir = os.path.join(root_dir, safe_dataset_name)
    else:
        # 标准目录模式
        save_dir = os.path.join(root_dir, 'raw', platform, dataset_name)
    
    # 确保保存目录存在
    os.makedirs(save_dir, exist_ok=True)
    
    print(f"DEBUG: 最终保存目录: {save_dir}")
    
    task = DownloadTask(
        platform=platform,
        dataset_name=dataset_name,
        download_url=download_url,
        save_dir=save_dir,
        auth_token=auth_token,
        retry=retry,
        retry_interval=retry_interval,
        progress_callback=progress_callback
    )
    
    task.start()
    return task
