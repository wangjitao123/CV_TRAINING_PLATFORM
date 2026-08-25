FROM python:3.10-slim-bookworm

# 强制使用国内阿里云源（Debian 12 bookworm 专用）
RUN cat > /etc/apt/sources.list.d/debian.sources << 'EOF'
Types: deb
URIs: https://mirrors.aliyun.com/debian
Suites: bookworm bookworm-updates
Components: main contrib non-free non-free-firmware
EOF

RUN cat > /etc/apt/sources.list.d/debian-security.sources << 'EOF'
Types: deb
URIs: https://mirrors.aliyun.com/debian-security
Suites: bookworm-security
Components: main contrib non-free non-free-firmware
EOF

# 安装 OpenCV / YOLO-World 必须依赖
# - libgl1, libglib2.0  : OpenCV
# - git                 : ultralytics 在使用 YOLO-World 时会运行 `pip install git+https://...` 拉 CLIP
RUN apt-get update && \
    apt-get install -y --no-install-recommends libgl1-mesa-glx libglib2.0-0 git && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
# 关键：先单独装 CPU 版 torch / torchvision，避免后面 ultralytics 触发安装默认的 GPU 版
# （GPU 版会拖 1.5GB+ 的 nvidia_cudnn / cublas / nccl / cusolver / triton wheel，build 巨慢）。
# 阿里云镜像了 PyTorch 官方 CPU wheel（注意它是文件目录，要用 -f 而非 --index-url）。
RUN pip install --no-cache-dir \
        -i https://pypi.tuna.tsinghua.edu.cn/simple \
        -f https://mirrors.aliyun.com/pytorch-wheels/cpu/ \
        torch==2.3.1+cpu torchvision==0.18.1+cpu
RUN pip install --no-cache-dir -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 预装 OpenAI CLIP（YOLO-World 需要）。
# 不要用 git+https://github.com/openai/CLIP.git —— 国内 docker build 网络拉不下来会 exit 128。
# PyPI 上的 openai-clip 就是 OpenAI 官方 CLIP 同一份代码，直接走清华镜像即可。
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
        ftfy regex openai-clip

COPY . .

EXPOSE 8002
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]

