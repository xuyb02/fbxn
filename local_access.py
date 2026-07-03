#!/usr/bin/env python3
"""
本地网站访问工具
用于直接访问本地部署目录中的网页文件
"""

import os
import webbrowser
import http.server
import socketserver
import threading
import time
import sys


class LocalServer:
    """本地HTTP服务器"""
    
    def __init__(self, port: int = 8081):
        self.port = port
        self.server = None
        self.server_thread = None
        self.running = False
    
    def start(self, directory: str):
        """启动本地服务器"""
        os.chdir(directory)
        
        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=directory, **kwargs)
        
        self.server = socketserver.TCPServer(("", self.port), Handler)
        self.running = True
        
        def run_server():
            while self.running:
                try:
                    self.server.serve_forever(poll_interval=0.5)
                except Exception:
                    break
        
        self.server_thread = threading.Thread(target=run_server, daemon=True)
        self.server_thread.start()
        
        # 等待服务器启动
        time.sleep(1)
        print(f"本地服务器已启动: http://localhost:{self.port}")
    
    def stop(self):
        """停止服务器"""
        self.running = False
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.server_thread:
            self.server_thread.join(timeout=2)


def check_deploy_files(directory: str) -> list:
    """检查部署目录中的文件"""
    required_files = [
        "index.html",
        "style.css",
        "script.js",
        "twin_sliders.js",
        "file_upload.js",
        "hopkinson_analysis.js"
    ]
    
    found = []
    missing = []
    
    for file in required_files:
        path = os.path.join(directory, file)
        if os.path.exists(path):
            size = os.path.getsize(path)
            found.append({"name": file, "size": size})
        else:
            missing.append(file)
    
    return found, missing


def main():
    """主函数"""
    # 部署目录
    deploy_dir = os.path.join(os.path.dirname(__file__), "deploy")
    
    print("=" * 60)
    print("本地网站访问工具")
    print("=" * 60)
    print(f"部署目录: {deploy_dir}")
    print()
    
    # 检查部署文件
    print("1. 检查部署文件...")
    found, missing = check_deploy_files(deploy_dir)
    
    if found:
        print("   已找到的文件:")
        for f in found:
            print(f"      {f['name']} ({f['size']} 字节)")
    
    if missing:
        print(f"   缺失的文件: {', '.join(missing)}")
        print()
        print("正在从static目录复制缺失文件...")
        
        static_dir = os.path.join(os.path.dirname(__file__), "static")
        for file in missing:
            src = os.path.join(static_dir, file)
            dst = os.path.join(deploy_dir, file)
            if os.path.exists(src):
                import shutil
                shutil.copy(src, dst)
                print(f"      [OK] {file}")
            else:
                print(f"      [FAIL] {file} 源文件不存在")
    
    print()
    
    # 启动本地服务器
    print("2. 启动本地服务器...")
    server = LocalServer(port=8081)
    
    try:
        server.start(deploy_dir)
        
        # 打开浏览器
        url = f"http://localhost:{server.port}"
        print(f"   [OK] 服务器启动成功")
        print(f"   [INFO] 访问地址: {url}")
        print()
        
        # 自动打开浏览器
        webbrowser.open(url)
        print(f"   [INFO] 已在浏览器中打开: {url}")
        
        print()
        print("按 Ctrl+C 停止服务器")
        print()
        
        # 保持服务器运行
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n   [INFO] 正在停止服务器...")
        server.stop()
        print("   [OK] 服务器已停止")
    except Exception as e:
        print(f"   [FAIL] 启动失败: {e}")
        server.stop()


if __name__ == "__main__":
    main()