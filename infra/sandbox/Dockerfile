# Agent Harness Sandbox 镜像
# 基于 python:3.11-slim，包含 pytest 和常用工具
#
# 构建命令：
#   docker build -t agent-harness-sandbox:latest .
#
# 使用：通过 config.py 的 sandbox_docker_image 配置项切换
#   sandbox_docker_image = "agent-harness-sandbox:latest"

FROM python:3.11-slim

# 安装 pytest 和常用包
RUN pip install --no-cache-dir pytest

# 创建非 root 用户（与容器 user="1000:1000" 对应）
RUN useradd -m -u 1000 sandbox

# 创建 workspace 目录
RUN mkdir -p /workspace && chown sandbox:sandbox /workspace

WORKDIR /workspace

USER sandbox
