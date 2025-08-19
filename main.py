import os
import sys
import argparse
from ui_launcher import launch_ui
from utils import init_directories, check_and_install_requirements

def main():
    parser = argparse.ArgumentParser(description='自动数据蒸馏工具')
    parser.add_argument('--port', type=int, default=7860, help='Web服务端口，默认7860')
    parser.add_argument('--root', type=str, default=os.path.dirname(os.path.abspath(__file__)), help='主数据集根目录')
    args = parser.parse_args()

    # 初始化目录结构
    init_directories(args.root)
    # 检查并安装依赖
    check_and_install_requirements()
    # 启动前端界面
    launch_ui(args.root, args.port)

if __name__ == '__main__':
    main()
