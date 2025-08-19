import gradio as gr
import os
import threading
import psutil
import time
import json
import pandas as pd
from dataset_downloader import download_dataset
from dataset_previewer import list_datasets, preview_dataset
from dataset_processor import extract_fields, convert_format, merge_datasets, append_dataset, clean_temp
from utils import get_log_file, get_resource_status, format_file_size

# 全局状态
current_tasks = {}
download_progress_states = {}

# 资源监控
def get_resource_status_str():
    status = get_resource_status()
    return f"内存占用: {status['memory_percent']}%\n磁盘占用: {status['disk_percent']}%\n剩余空间: {status['disk_free']}\n总空间: {status['disk_total']}"

def launch_ui(root_dir, port=7860):
    # 先定义所有需要的函数
    def update_download_progress(task_id, progress, status, message=None):
        """更新下载进度的回调函数，保存状态到全局变量"""
        global download_progress_states
        
        # 获取任务信息
        task_info = download_progress_states.get(task_id, {})
        platform = task_info.get('platform', '')
        dataset_name = task_info.get('dataset_name', '')
        
        download_progress_states[task_id] = {
            'progress': progress,
            'status': status,
            'message': message,
            'timestamp': time.time(),
            'platform': platform,
            'dataset_name': dataset_name
        }
        
    def format_download_status():
        """格式化下载状态，用于界面显示"""
        if not download_progress_states:
            return "没有活动的下载任务"
            
        messages = []
        for task_id, info in download_progress_states.items():
            # 获取数据集信息
            platform = info.get('platform', '')
            dataset_name = info.get('dataset_name', '未知数据集')
            download_dir = info.get('download_dir', root_dir)
            
            # 创建进度条
            progress_value = info.get('progress', 0)
            progress_bar = f"[{'=' * int(progress_value/5)}{' ' * (20-int(progress_value/5))}] {progress_value}%"
            
            # 获取状态和消息
            status = info.get('status', '未知')
            message = info.get('message', '')
            
            # 格式化显示信息
            task_info = f"{platform}/{dataset_name}: {progress_bar} 状态: {status}"
            
            # 如果不是默认目录，显示下载目录
            if download_dir != root_dir:
                task_info += f"\n  下载目录: {download_dir}"
            
            if message:
                task_info += f"\n  消息: {message}"
                
            messages.append(task_info)
            
        return "\n\n".join(messages)

    def do_download(platform, dataset_name, download_url, download_dir, auth_token, retry, retry_interval):
        """处理下载按钮点击事件"""
        print(f"[DEBUG] do_download 被调用了！参数: platform={platform}, dataset_name={dataset_name}, download_url={download_url}")
        
        # 数据验证
        if not platform:
            return "错误：请选择平台"
        
        # 针对ModelScope平台的特殊处理
        if platform == 'modelscope':
            # 如果提供了下载链接但没有数据集名称，可以从URL中提取
            if download_url and not dataset_name:
                # 处理模型URL (例如 https://www.modelscope.cn/models/pai/DistilQwen_100k)
                if '/models/' in download_url:
                    url_parts = download_url.split('/models/')
                    if len(url_parts) > 1 and url_parts[1]:
                        extracted_name = url_parts[1].rstrip('/')
                        if '/' in extracted_name:  # 确保格式正确
                            dataset_name = extracted_name
                # 处理数据集URL (例如 https://www.modelscope.cn/datasets/wyhewy/distill_r1_sft_zh)
                elif '/datasets/' in download_url:
                    url_parts = download_url.split('/datasets/')
                    if len(url_parts) > 1 and url_parts[1]:
                        extracted_name = url_parts[1].rstrip('/')
                        
                        # 移除可能的 /files 后缀
                        if extracted_name.endswith('/files'):
                            extracted_name = extracted_name[:-6]  # 移除 '/files'
                        
                        if '/' in extracted_name:  # 确保格式正确
                            dataset_name = extracted_name
                            print(f"[DEBUG] 从URL提取数据集名称: {dataset_name}")
                        else:
                            print(f"[DEBUG] URL格式不正确，无法提取有效的数据集名称: {extracted_name}")
                else:
                    print(f"[DEBUG] 无法识别的ModelScope URL格式: {download_url}")
                            
        # 验证输入
        # 如果是ModelScope平台且提供了下载链接，则数据集名称可选
        if platform == 'modelscope' and download_url:
            if not dataset_name:
                # 从URL自动生成一个唯一名称
                import hashlib
                hash_value = hashlib.md5(download_url.encode()).hexdigest()[:8]
                dataset_name = f"auto_downloaded_{hash_value}"
        else:
            # 其他情况下，数据集名称是必需的
            if not dataset_name:
                return "错误：请输入数据集名称"
            
            # 检查数据集名称格式 (两个平台都需要 '用户名/仓库名' 格式)
            if '/' not in dataset_name and platform != 'modelscope':
                return f"错误：{platform}数据集名称格式应为 '用户名/数据集名'，例如 'facebook/opt-350m'"
        
        # 检查是否已有相同任务
        if dataset_name in current_tasks and current_tasks[dataset_name].is_alive():
            return f"已有相同数据集 '{dataset_name}' 的下载任务正在进行中"
        
        # 如果是ModelScope平台，确保有下载URL
        actual_download_url = download_url
        if platform == 'modelscope' and not download_url:
            if '/' in dataset_name:
                actual_download_url = f"https://www.modelscope.cn/models/{dataset_name}"
            else:
                return "错误：对于ModelScope平台，必须提供下载链接或有效的数据集名称(格式为'用户名/数据集名')"
        
        # 创建任务ID
        import time as time_module
        task_id = f"{platform}_{dataset_name.replace('/', '_')}_{int(time_module.time())}"
        
        # 确定使用的下载目录
        actual_download_dir = download_dir.strip() if download_dir.strip() else root_dir
        
        # 如果是自定义目录，不创建额外的目录结构
        if actual_download_dir != root_dir:
            # 自定义目录：只确保目录存在，不创建额外结构
            try:
                os.makedirs(actual_download_dir, exist_ok=True)
            except Exception as e:
                return f"错误：创建目录失败: {str(e)}"
        else:
            # 项目默认目录：创建标准结构
            try:
                # 创建主目录
                os.makedirs(actual_download_dir, exist_ok=True)
                
                # 创建平台子目录结构
                raw_dir = os.path.join(actual_download_dir, 'raw')
                os.makedirs(raw_dir, exist_ok=True)
                
                # 创建平台特定的子目录
                platform_dir = os.path.join(raw_dir, platform)
                os.makedirs(platform_dir, exist_ok=True)
                
                # 确保临时、处理和日志目录也存在
                os.makedirs(os.path.join(actual_download_dir, 'temp'), exist_ok=True)
                os.makedirs(os.path.join(actual_download_dir, 'processed'), exist_ok=True)
                os.makedirs(os.path.join(actual_download_dir, 'logs'), exist_ok=True)
                
            except Exception as e:
                return f"错误：创建目录结构失败: {str(e)}"
        
        # 记录初始状态
        download_progress_states[task_id] = {
            'progress': 0,
            'status': 'starting',
            'message': '准备下载...',
            'timestamp': time_module.time(),
            'platform': platform,
            'dataset_name': dataset_name,
            'download_dir': actual_download_dir
        }
        
        # 启动下载任务
        task = download_dataset(
            platform=platform, 
            dataset_name=dataset_name, 
            download_url=actual_download_url, 
            root_dir=actual_download_dir, 
            auth_token=auth_token, 
            retry=int(retry), 
            retry_interval=int(retry_interval),
            progress_callback=update_download_progress
        )
        current_tasks[dataset_name] = task
        
        # 等待一小段时间让初始状态设置完成
        time_module.sleep(0.5)
        
        # 返回当前下载状态而不是简单的启动消息
        return format_download_status()

    def refresh_download_status():
        """刷新下载状态"""
        return format_download_status()

    def sync_download_dir(download_dir_value):
        """同步下载目录到预览目录"""
        try:
            print(f"[DEBUG] sync_download_dir called with: {download_dir_value}")
            if download_dir_value and download_dir_value.strip():
                synced_dir = download_dir_value.strip()
                print(f"[DEBUG] 同步下载目录: {synced_dir}")
                return synced_dir
            else:
                # 如果下载目录为空，使用默认目录
                default_dir = root_dir
                print(f"[DEBUG] 使用默认目录: {default_dir}")
                return default_dir
        except Exception as e:
            print(f"同步目录时出错: {str(e)}")
            return root_dir

    def refresh_ds(preview_dir_value=None):
        """刷新数据集列表，支持自定义预览目录"""
        print(f"[DEBUG] refresh_ds called with preview_dir_value: {preview_dir_value}")
        
        # 确定要扫描的目录
        if preview_dir_value and preview_dir_value.strip():
            scan_dir = preview_dir_value.strip()
        else:
            scan_dir = root_dir
        
        print(f"[DEBUG] 扫描目录: {scan_dir}")
        
        try:
            # 检查是否是自定义目录（直接包含数据集文件夹）
            project_dir = os.path.dirname(os.path.abspath(__file__))
            try:
                is_custom_dir = not os.path.samefile(scan_dir, project_dir)
            except (OSError, FileNotFoundError):
                is_custom_dir = os.path.abspath(scan_dir) != os.path.abspath(project_dir)
            
            print(f"[DEBUG] 是否为自定义目录: {is_custom_dir}")
            datasets = []
            
            if is_custom_dir and scan_dir != root_dir:
                # 自定义目录：直接扫描目录中的数据集文件夹
                print(f"[DEBUG] 使用自定义目录扫描模式")
                if os.path.exists(scan_dir):
                    for item in os.listdir(scan_dir):
                        item_path = os.path.join(scan_dir, item)
                        if os.path.isdir(item_path) and not item.startswith('.'):
                            # 检查是否包含数据文件
                            has_data_files = False
                            for file in os.listdir(item_path):
                                if file.endswith(('.json', '.jsonl', '.csv', '.txt', '.py')):
                                    has_data_files = True
                                    break
                            if has_data_files:
                                datasets.append(f"custom/{item}")
            else:
                # 标准目录：使用原有的扫描逻辑
                print(f"[DEBUG] 使用标准目录扫描模式")
                ds = list_datasets(scan_dir)
                datasets = [f"{d['platform']}/{d['name']}" for d in ds]
            
            print(f"[DEBUG] 发现数据集: {datasets}")
            # 返回Dropdown的更新格式
            return gr.Dropdown(choices=datasets, value=None)
        except Exception as e:
            print(f"刷新数据集列表时出错: {str(e)}")
            return gr.Dropdown(choices=[], value=None)

    def do_preview(ds, page, sample_size, preview_dir_value=None):
        """预览选定的数据集内容，支持自定义预览目录"""
        print(f"[DEBUG] do_preview called with ds={ds}, page={page}, sample_size={sample_size}, preview_dir_value={preview_dir_value}")
        
        if not ds:
            return []
        
        # 确定要使用的目录
        if preview_dir_value and preview_dir_value.strip():
            base_dir = preview_dir_value.strip()
        else:
            base_dir = root_dir
            
        print(f"[DEBUG] 使用基础目录: {base_dir}")
            
        ds_info = ds.split('/')
        if len(ds_info) != 2:
            print(f"[DEBUG] 数据集格式错误: {ds}")
            return [{"error": "数据集格式不正确，应为'平台/数据集名'"}]
        
        platform, dataset_name = ds_info
        print(f"[DEBUG] 平台: {platform}, 数据集名: {dataset_name}")
        
        # 查找数据集路径
        if platform == 'custom':
            # 自定义目录模式：直接在base_dir中查找
            ds_path = os.path.join(base_dir, dataset_name)
            print(f"[DEBUG] 自定义模式，数据集路径: {ds_path}")
        else:
            # 标准目录模式：查找raw或processed目录
            raw_path = os.path.join(base_dir, 'raw', platform, dataset_name)
            processed_path = os.path.join(base_dir, 'processed', platform, dataset_name)
            
            print(f"[DEBUG] 检查路径: {raw_path}")
            print(f"[DEBUG] 检查路径: {processed_path}")
            
            if os.path.exists(raw_path):
                ds_path = raw_path
                print(f"[DEBUG] 使用raw路径: {ds_path}")
            elif os.path.exists(processed_path):
                ds_path = processed_path
                print(f"[DEBUG] 使用processed路径: {ds_path}")
            else:
                print(f"[DEBUG] 找不到数据集路径")
                return [{"error": f"找不到数据集路径: {ds}"}]
        
        if not os.path.exists(ds_path):
            print(f"[DEBUG] 数据集路径不存在: {ds_path}")
            return [{"error": f"找不到数据集路径: {ds}"}]
            
        print(f"[DEBUG] 最终数据集路径: {ds_path}")
        
        # 加载数据集内容
        try:
            print(f"[DEBUG] 调用preview_dataset函数")
            data, total_count = preview_dataset(ds_path, int(sample_size), int(page))
            print(f"[DEBUG] preview_dataset返回数据长度: {len(data) if data else 0}, 总数: {total_count}")
            if not data:
                return [{"info": f"数据集为空或无法读取: {ds}"}]
            
            # 转换数据格式为适合Gradio Dataframe的格式
            if isinstance(data, list) and len(data) > 0:
                if isinstance(data[0], dict):
                    # 将字典列表转换为pandas DataFrame格式
                    try:
                        import pandas as pd
                        df = pd.DataFrame(data)
                        print(f"[DEBUG] 转换为DataFrame，形状: {df.shape}")
                        print(f"[DEBUG] DataFrame列名: {list(df.columns)}")
                        print(f"[DEBUG] DataFrame头几行:\n{df.head()}")
                        
                        # 确保所有列都是字符串类型以便在Gradio中正确显示
                        for col in df.columns:
                            df[col] = df[col].astype(str)
                        
                        # 返回DataFrame的值和列名
                        return df
                    except Exception as e:
                        print(f"[DEBUG] DataFrame转换失败: {str(e)}")
                        # 如果DataFrame转换失败，返回字典格式
                        return data
                else:
                    return data
            else:
                return data
                
        except Exception as e:
            print(f"[DEBUG] 预览数据集时发生异常: {str(e)}")
            return [{"error": f"预览数据集时出错: {str(e)}"}]

    def do_process(src_ds, field_map, out_format):
        import json
        ds_info = src_ds.split('/')
        src_path = os.path.join(root_dir, 'raw', ds_info[0], ds_info[1]) if os.path.exists(os.path.join(root_dir, 'raw', ds_info[0], ds_info[1])) else os.path.join(root_dir, 'processed', ds_info[0], ds_info[1])
        files = [f for f in os.listdir(src_path) if f.endswith(('.json','.jsonl','.csv'))]
        if not files:
            return '未找到数据文件'
        file_path = os.path.join(src_path, files[0])
        temp_dir = os.path.join(root_dir, 'temp', f'{ds_info[1]}_task')
        os.makedirs(temp_dir, exist_ok=True)
        out_path = os.path.join(root_dir, 'processed', ds_info[1]+f'_processed.{out_format}')
        # 字段映射
        if field_map:
            with open(file_path, 'r', encoding='utf-8') as f:
                if file_path.endswith('.json'):
                    data = json.load(f)
                elif file_path.endswith('.jsonl'):
                    data = [json.loads(line) for line in f]
                elif file_path.endswith('.csv'):
                    import pandas as pd
                    data = pd.read_csv(file_path).to_dict(orient='records')
            data = extract_fields(data, json.loads(field_map))
            with open(temp_dir+'/mapped.json', 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            file_path = temp_dir+'/mapped.json'
        convert_format(file_path, out_path, out_format)
        return f'处理完成，可在 {out_path} 查看'

    def show_log(log_type):
        """获取日志内容"""
        log_path = get_log_file(root_dir, log_type)
        if os.path.exists(log_path):
            with open(log_path, 'r', encoding='utf-8') as f:
                return f.read()[-2000:]
        return '暂无日志'

    def on_platform_change(platform):
        """当平台选择变化时更新UI提示"""
        if platform == 'modelscope':
            return "ModelScope平台必须提供完整URL，如https://www.modelscope.cn/models/pai/DistilQwen_100k"
        else:
            return ""

    # 定义自定义CSS
    custom_css = """
    .modern-btn {
        border-radius: 4px !important;
        border: 1px solid rgba(0, 0, 0, 0.1) !important;
        background: linear-gradient(to bottom, #f8f9fa, #e9ecef) !important;
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05) !important;
    }
    .modern-btn:hover {
        background: linear-gradient(to bottom, #e9ecef, #dee2e6) !important;
    }
    .primary-btn {
        background: linear-gradient(to bottom, #0078d4, #0063b1) !important;
        color: white !important;
        border: none !important;
        box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2) !important;
    }
    .primary-btn:hover {
        background: linear-gradient(to bottom, #106ebe, #005a9e) !important;
    }
    .directory-input {
        border: 1px solid #ddd !important;
        border-radius: 4px !important;
        padding: 8px !important;
    }
    .directory-input:focus {
        border-color: #0078d4 !important;
        box-shadow: 0 0 0 2px rgba(0, 120, 212, 0.2) !important;
    }
    """
    
    with gr.Blocks(title='自动数据蒸馏工具', css=custom_css) as demo:
        gr.Markdown('# 自动数据蒸馏工具')
        
        with gr.Tab('下载配置区'):
            platform = gr.Dropdown(['huggingface', 'modelscope'], label='平台')
            dataset_name = gr.Textbox(label='数据集名称', placeholder='可选，如提供下载链接则可自动提取')
            download_url = gr.Textbox(label='下载地址', placeholder='ModelScope平台必须提供完整URL，如https://www.modelscope.cn/models/pai/DistilQwen_100k')
            
            # 添加下载目录选择
            download_dir = gr.Textbox(
                label='下载目录',
                value='',
                placeholder=f'留空使用默认目录 ({root_dir}) 或输入完整路径',
                interactive=True,
                elem_classes="directory-input"
            )
            
            auth_token = gr.Textbox(label='API密钥/令牌', type='password')
            retry = gr.Number(value=3, label='重试次数')
            retry_interval = gr.Number(value=5, label='重试间隔(秒)')
            
            with gr.Row():
                download_btn = gr.Button('开始下载', elem_classes="primary-btn")
                refresh_status_btn = gr.Button('刷新进度', elem_classes="modern-btn")
                
            # 显示下载进度的文本框，增加高度以便显示多个下载任务
            download_status = gr.Textbox(label='下载进度', interactive=False, lines=10)

        with gr.Tab('数据预览与选择区'):
            with gr.Row():
                preview_dir = gr.Textbox(
                    label='预览目录',
                    value='',
                    placeholder='留空使用下载配置区的目录，或输入完整路径',
                    interactive=True,
                    elem_classes="directory-input"
                )
                sync_dir_btn = gr.Button('同步下载目录', size='sm', elem_classes="modern-btn")
            
            with gr.Row():
                refresh_btn = gr.Button('刷新数据集列表', elem_classes="modern-btn")
                ds_list = gr.Dropdown([], label='选择数据集')
            
            with gr.Row():
                page = gr.Number(value=1, label='页码')
                sample_size = gr.Number(value=20, label='每页条数')
                preview_btn = gr.Button('预览', elem_classes="primary-btn")
            
            preview_out = gr.Dataframe(
                interactive=False,
                wrap=True
            )

        with gr.Tab('数据加工转换区'):
            src_ds = gr.Dropdown([], label='源数据集')
            field_map = gr.Textbox(label='字段映射(如{"instruction":"inst","input":"inp"})')
            out_format = gr.Dropdown(['json','jsonl','csv'], label='输出格式')
            process_btn = gr.Button('开始加工')
            process_status = gr.Textbox(label='加工进度', interactive=False)

        with gr.Tab('日志与监控'):
            log_type = gr.Dropdown(['download','process','general'], label='日志类型')
            log_out = gr.Textbox(label='日志内容', lines=10)
            resource_btn = gr.Button('刷新资源状态')
            resource_out = gr.Textbox(label='资源状态')
            
            # 添加示例与使用说明
            example_section = gr.Markdown("""
            ## 使用指南
            
            ### Hugging Face数据集:
            - 平台选择：huggingface
            - 数据集格式：facebook/opt-350m 或 huggingface/dataset-preview
            - 需要API令牌：可在Hugging Face个人设置中获取
            
            ### ModelScope数据集:
            - 平台选择：modelscope
            - 数据集格式：可选填（留空时将从URL中提取或自动生成）
            - 下载链接：必填，如 https://www.modelscope.cn/models/pai/DistilQwen_100k
            - 需要API令牌：可在ModelScope个人设置中获取
            
            > 注意: 对于ModelScope平台，必须提供完整的下载链接。如果未提供数据集名称，系统将尝试从URL中提取或自动生成一个名称。
            """)

        # 事件绑定
        download_btn.click(
            fn=do_download, 
            inputs=[platform, dataset_name, download_url, download_dir, auth_token, retry, retry_interval], 
            outputs=download_status
        )
        
        refresh_status_btn.click(
            fn=refresh_download_status,
            outputs=download_status
        )
            
        # 设置平台下拉框变化时的响应
        platform.change(
            fn=on_platform_change,
            inputs=[platform],
            outputs=[download_url]
        )
        
        # 预览区域事件绑定
        refresh_btn.click(refresh_ds, inputs=[preview_dir], outputs=[ds_list])
        preview_btn.click(do_preview, inputs=[ds_list, page, sample_size, preview_dir], outputs=[preview_out])
        sync_dir_btn.click(sync_download_dir, inputs=[download_dir], outputs=[preview_dir])
        
        # 处理区域事件绑定
        src_ds.change(refresh_ds, inputs=[preview_dir], outputs=[src_ds])
        process_btn.click(do_process, [src_ds, field_map, out_format], process_status)
        log_type.change(show_log, [log_type], log_out)
        resource_btn.click(get_resource_status_str, None, resource_out)

    demo.launch(server_name='0.0.0.0', server_port=port, share=False)
