# 贡献指南 (Contributing Guide)

感谢您对自动数据蒸馏工具项目的关注！我们欢迎所有形式的贡献，包括但不限于代码、文档、问题报告和功能建议。

## 🤝 贡献方式

### 1. 问题报告 (Issue Reports)
- 在提交问题前，请先搜索现有的Issues，避免重复
- 使用清晰、描述性的标题
- 提供详细的问题描述，包括：
  - 操作系统和Python版本
  - 错误信息或日志
  - 重现步骤
  - 期望的行为

### 2. 功能建议 (Feature Requests)
- 描述您希望添加的功能
- 解释为什么这个功能对项目有价值
- 如果可能，提供实现的初步想法

### 3. 代码贡献 (Code Contributions)
- Fork 本仓库
- 创建功能分支
- 提交代码更改
- 创建Pull Request

## 🚀 开发环境设置

### 1. Fork 和 Clone
```bash
# Fork 仓库到您的GitHub账户
# 然后克隆到本地
git clone https://github.com/YOUR_USERNAME/DataCreator.git
cd DataCreator
```

### 2. 设置开发环境
```bash
# 创建conda环境
conda create -n datacreator-dev python=3.12
conda activate datacreator-dev

# 安装依赖
pip install -r requirements.txt

# 安装开发依赖（可选）
pip install pytest black flake8 isort
```

### 3. 运行测试
```bash
# 启动应用测试
python main.py --ui

# 如果有单元测试（可选）
pytest tests/
```

## 📝 代码规范

### 1. 代码风格
- 使用Python PEP 8编码规范
- 推荐使用`black`进行代码格式化
- 使用`flake8`进行代码检查
- 使用`isort`进行导入排序

```bash
# 格式化代码
black .

# 检查代码风格
flake8 .

# 排序导入
isort .
```

### 2. 命名规范
- **文件名**: 使用小写字母和下划线，如`dataset_downloader.py`
- **类名**: 使用PascalCase，如`DatasetDownloader`
- **函数名**: 使用snake_case，如`download_dataset`
- **常量**: 使用大写字母和下划线，如`DEFAULT_PORT`

### 3. 文档规范
- 所有公共函数和类都应该有文档字符串
- 使用Google风格的文档字符串
- 重要的代码块应该有注释说明

```python
def download_dataset(platform, dataset_name, download_url=None):
    """从指定平台下载数据集
    
    Args:
        platform (str): 平台名称，如'huggingface'或'modelscope'
        dataset_name (str): 数据集名称
        download_url (str, optional): 下载URL，对ModelScope平台必需
        
    Returns:
        bool: 下载是否成功
        
    Raises:
        ValueError: 当参数无效时
        ConnectionError: 当网络连接失败时
    """
    pass
```

## 🔄 提交流程

### 1. 创建分支
```bash
# 从main分支创建新分支
git checkout -b feature/your-feature-name

# 或者修复bug
git checkout -b fix/bug-description
```

### 2. 分支命名规范
- **功能分支**: `feature/功能描述`
- **修复分支**: `fix/问题描述`
- **文档分支**: `docs/文档更新`
- **重构分支**: `refactor/重构描述`

### 3. 提交信息格式
```
类型(范围): 简短描述

详细描述（可选）

- 更改1
- 更改2
- 更改3
```

**类型示例**:
- `feat`: 新功能
- `fix`: 修复bug
- `docs`: 文档更新
- `style`: 代码格式化
- `refactor`: 代码重构
- `test`: 测试相关
- `chore`: 其他更改

**示例**:
```
feat(downloader): 添加断点续传功能

- 实现下载进度保存
- 支持从中断点继续下载
- 添加下载状态检查
```

### 4. 推送和Pull Request
```bash
# 推送分支
git push origin feature/your-feature-name

# 在GitHub上创建Pull Request
# 提供详细的PR描述
```

## 📋 Pull Request 检查清单

在提交PR之前，请确保：

- [ ] 代码遵循项目的编码规范
- [ ] 所有测试都通过
- [ ] 添加了适当的文档和注释
- [ ] 更新了相关的README或文档
- [ ] 提交信息清晰明确
- [ ] 没有合并冲突
- [ ] 功能在本地环境测试通过

## 🎯 贡献重点领域

我们特别欢迎以下方面的贡献：

### 1. 平台支持扩展
- 添加新的数据集平台支持
- 改进现有平台的下载稳定性
- 支持更多的认证方式

### 2. 数据处理功能
- 新的数据格式支持
- 数据清洗和预处理功能
- 数据质量检查工具

### 3. 用户界面改进
- UI/UX优化
- 新的界面组件
- 响应式设计改进

### 4. 性能优化
- 下载速度优化
- 内存使用优化
- 并发处理改进

### 5. 文档和示例
- 使用教程和示例
- API文档完善
- 多语言支持

## 🐛 报告Bug

### Bug报告模板
```markdown
**Bug描述**
简短清晰地描述bug

**重现步骤**
1. 进入 '...'
2. 点击 '....'
3. 滚动到 '....'
4. 看到错误

**期望行为**
描述您期望发生的情况

**截图**
如果适用，添加截图帮助解释问题

**环境信息**
- 操作系统: [如 Ubuntu 20.04]
- Python版本: [如 3.12.11]
- 项目版本: [如 v1.0.0]

**额外信息**
添加任何其他关于问题的信息
```

## 💡 功能请求

### 功能请求模板
```markdown
**功能描述**
清晰简洁地描述您想要的功能

**问题或需求**
描述这个功能要解决的问题

**解决方案**
描述您希望的解决方案

**替代方案**
描述您考虑过的其他替代方案

**额外信息**
添加任何其他信息或截图
```

## 📞 联系方式

如果您有任何问题或需要帮助：

- **GitHub Issues**: 在项目页面创建Issue
- **邮箱**: 3303064771@qq.com
- **讨论区**: 使用GitHub Discussions功能

## 🏆 贡献者认可

我们会在以下地方感谢贡献者：
- README.md中的贡献者列表
- 发布说明中提及重要贡献
- 项目网站（如果有）

## 📄 许可证

通过贡献代码，您同意您的贡献将在MIT许可证下发布。

---

再次感谢您的贡献！每一个贡献都让这个项目变得更好。🎉
