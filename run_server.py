#!/usr/bin/env python3
"""
项目启动脚本
"""
import sys
import time
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

import uvicorn

from app.core.config import app_config

if __name__ == "__main__":
    print("\n" + "="*60)
    print("🚀 正在启动服务器...")
    print("="*60)
    time.sleep(1)
    
    print("\n✅ 服务器启动成功！")
    print(f"📡 前端页面: http://{app_config.SERVER_HOST}:{app_config.SERVER_PORT}")
    print(f"📋 API 文档: http://{app_config.SERVER_HOST}:{app_config.SERVER_PORT}/docs")
    print("="*60 + "\n")
    
    uvicorn.run(
        "app.main:app",
        host=app_config.SERVER_HOST,
        port=app_config.SERVER_PORT,
        reload=False
    )
