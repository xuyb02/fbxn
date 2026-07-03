#!/usr/bin/env python3
"""
GitHub Pages自动部署脚本
将材料性能分析系统部署到GitHub Pages
"""

import os
import sys
import subprocess
import json
import urllib.request
import urllib.error


class GitHubPagesDeployer:
    """GitHub Pages部署器"""
    
    def __init__(self, username: str, repo_name: str):
        self.username = username
        self.repo_name = repo_name
        self.base_url = f"https://{username}.github.io/{repo_name}"
        self.deploy_dir = os.path.join(os.path.dirname(__file__), "deploy")
        self.root_dir = os.path.dirname(__file__)
    
    def run_command(self, cmd: str, cwd: str = None) -> dict:
        """运行命令并返回结果"""
        try:
            result = subprocess.run(
                cmd,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=60
            )
            return {
                "success": result.returncode == 0,
                "stdout": result.stdout.strip(),
                "stderr": result.stderr.strip(),
                "returncode": result.returncode
            }
        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "stdout": "",
                "stderr": "命令执行超时",
                "returncode": -1
            }
        except Exception as e:
            return {
                "success": False,
                "stdout": "",
                "stderr": str(e),
                "returncode": -1
            }
    
    def check_git_installed(self) -> bool:
        """检查Git是否安装"""
        result = self.run_command("git --version")
        if result["success"]:
            print(f"[OK] Git已安装: {result['stdout']}")
            return True
        print("[FAIL] Git未安装，请先安装Git")
        return False
    
    def check_gh_cli_installed(self) -> bool:
        """检查GitHub CLI是否安装"""
        result = self.run_command("gh --version")
        if result["success"]:
            print(f"[OK] GitHub CLI已安装: {result['stdout']}")
            return True
        print("[WARN] GitHub CLI未安装，将使用传统Git方式")
        return False
    
    def check_git_config(self) -> bool:
        """检查Git配置"""
        result_name = self.run_command("git config --global user.name")
        result_email = self.run_command("git config --global user.email")
        
        if result_name["success"] and result_email["success"]:
            print(f"[OK] Git用户: {result_name['stdout']}")
            print(f"[OK] Git邮箱: {result_email['stdout']}")
            return True
        
        print("[WARN] Git用户信息未配置")
        print("建议配置:")
        print("  git config --global user.name \"Your Name\"")
        print("  git config --global user.email \"your.email@example.com\"")
        return False
    
    def check_deploy_files(self) -> bool:
        """检查部署文件"""
        required_files = [
            "index.html",
            "style.css",
            "script.js",
            "twin_sliders.js",
            "file_upload.js",
            "hopkinson_analysis.js"
        ]
        
        print("\n检查部署文件...")
        all_found = True
        
        for file in required_files:
            path = os.path.join(self.deploy_dir, file)
            if os.path.exists(path):
                size = os.path.getsize(path)
                print(f"  [OK] {file} ({size} 字节)")
            else:
                print(f"  [FAIL] {file} 缺失")
                all_found = False
        
        return all_found
    
    def prepare_deploy_files(self) -> bool:
        """准备部署文件"""
        print("\n准备部署文件...")
        
        # 确保部署目录存在
        os.makedirs(self.deploy_dir, exist_ok=True)
        
        # 复制文件
        files_to_copy = [
            ("static/index.html", "index.html"),
            ("static/style.css", "style.css"),
            ("static/script.js", "script.js"),
            ("static/twin_sliders.js", "twin_sliders.js"),
            ("static/file_upload.js", "file_upload.js"),
            ("static/hopkinson_analysis.js", "hopkinson_analysis.js")
        ]
        
        import shutil
        all_copied = True
        
        for src_rel, dst in files_to_copy:
            src = os.path.join(self.root_dir, src_rel)
            dst_path = os.path.join(self.deploy_dir, dst)
            
            if os.path.exists(src):
                shutil.copy(src, dst_path)
                print(f"  [OK] {dst}")
            else:
                print(f"  [FAIL] {dst} 源文件不存在")
                all_copied = False
        
        # 修改index.html中的资源路径
        index_path = os.path.join(self.deploy_dir, "index.html")
        if os.path.exists(index_path):
            with open(index_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            # 将绝对路径改为相对路径
            content = content.replace('/static/style.css', './style.css')
            content = content.replace('/static/script.js', './script.js')
            content = content.replace('/static/twin_sliders.js', './twin_sliders.js')
            content = content.replace('/static/file_upload.js', './file_upload.js')
            content = content.replace('/static/hopkinson_analysis.js', './hopkinson_analysis.js')
            
            with open(index_path, "w", encoding="utf-8") as f:
                f.write(content)
            
            print("  [OK] 资源路径已更新为相对路径")
        
        return all_copied
    
    def create_github_repo(self) -> bool:
        """使用GitHub CLI创建仓库"""
        print("\n创建GitHub仓库...")
        
        # 检查仓库是否已存在
        result = self.run_command(f"gh repo view {self.username}/{self.repo_name}")
        if result["success"]:
            print(f"[OK] 仓库 {self.username}/{self.repo_name} 已存在")
            return True
        
        # 创建新仓库
        result = self.run_command(
            f"gh repo create {self.repo_name} --public --description \"材料性能分析系统 - GitHub Pages部署\" --homepage {self.base_url}"
        )
        
        if result["success"]:
            print("[OK] 仓库创建成功")
            return True
        
        print(f"[FAIL] 仓库创建失败: {result['stderr']}")
        return False
    
    def setup_git_repo(self) -> bool:
        """设置Git仓库"""
        print("\n设置Git仓库...")
        
        os.chdir(self.deploy_dir)
        
        # 检查是否已有.git目录
        if os.path.exists(".git"):
            print("[INFO] Git仓库已存在")
            return True
        
        # 初始化Git仓库
        result = self.run_command("git init")
        if not result["success"]:
            print(f"[FAIL] Git初始化失败: {result['stderr']}")
            return False
        
        # 创建gh-pages分支
        result = self.run_command("git checkout -b gh-pages")
        if not result["success"]:
            print(f"[FAIL] 创建分支失败: {result['stderr']}")
            return False
        
        # 添加远程仓库
        remote_url = f"https://github.com/{self.username}/{self.repo_name}.git"
        result = self.run_command(f"git remote add origin {remote_url}")
        if not result["success"]:
            print(f"[FAIL] 添加远程仓库失败: {result['stderr']}")
            return False
        
        print("[OK] Git仓库设置完成")
        return True
    
    def commit_and_push(self) -> bool:
        """提交并推送到GitHub"""
        print("\n提交并推送代码...")
        
        os.chdir(self.deploy_dir)
        
        # 添加所有文件
        result = self.run_command("git add .")
        if not result["success"]:
            print(f"[FAIL] 添加文件失败: {result['stderr']}")
            return False
        
        # 提交
        commit_msg = f"Deploy to GitHub Pages - {self.repo_name}"
        result = self.run_command(f'git commit -m "{commit_msg}"')
        if not result["success"]:
            print(f"[FAIL] 提交失败: {result['stderr']}")
            return False
        
        # 推送
        result = self.run_command("git push -u origin gh-pages")
        if result["success"]:
            print("[OK] 推送成功")
            return True
        
        print(f"[FAIL] 推送失败: {result['stderr']}")
        return False
    
    def configure_pages(self) -> bool:
        """配置GitHub Pages"""
        print("\n配置GitHub Pages...")
        
        # 使用gh CLI配置
        result = self.run_command(
            f"gh repo edit {self.username}/{self.repo_name} --enable-pages --branch gh-pages --path /"
        )
        
        if result["success"]:
            print("[OK] GitHub Pages配置完成")
            return True
        
        print(f"[WARN] 自动配置失败，需要手动配置: {result['stderr']}")
        print("手动配置步骤:")
        print(f"  1. 打开 https://github.com/{self.username}/{self.repo_name}/settings/pages")
        print("  2. 设置 Source: gh-pages 分支, / (root)")
        print("  3. 点击 Save")
        return False
    
    def verify_deployment(self) -> dict:
        """验证部署结果"""
        print("\n" + "=" * 60)
        print("验证部署结果")
        print("=" * 60)
        
        result = {
            "url": self.base_url,
            "steps": []
        }
        
        # 等待页面生效
        print("\n等待GitHub Pages生效 (最多等待60秒)...")
        max_wait = 60
        wait_interval = 5
        waited = 0
        
        while waited < max_wait:
            try:
                response = urllib.request.urlopen(self.base_url, timeout=10)
                status_code = response.getcode()
                
                if status_code == 200:
                    content = response.read().decode('utf-8')
                    result["steps"].append({
                        "step": "网站访问",
                        "status": "success",
                        "message": f"HTTP {status_code}, 内容长度: {len(content)} 字节"
                    })
                    print(f"[OK] 网站可访问!")
                    break
                else:
                    result["steps"].append({
                        "step": "网站访问",
                        "status": "warning",
                        "message": f"HTTP {status_code}"
                    })
            except urllib.error.HTTPError as e:
                result["steps"].append({
                    "step": "网站访问",
                    "status": "error",
                    "message": f"HTTP Error: {e.code}"
                })
            except Exception as e:
                result["steps"].append({
                    "step": "网站访问",
                    "status": "error",
                    "message": str(e)
                })
            
            print(f"  等待中 ({waited}/{max_wait}秒)...")
            import time
            time.sleep(wait_interval)
            waited += wait_interval
        
        # 检查资源文件
        resources = ["style.css", "script.js", "twin_sliders.js"]
        for resource in resources:
            url = f"{self.base_url}/{resource}"
            try:
                response = urllib.request.urlopen(url, timeout=5)
                if response.getcode() == 200:
                    result["steps"].append({
                        "step": f"资源 {resource}",
                        "status": "success",
                        "message": "加载成功"
                    })
                    print(f"[OK] {resource} 加载成功")
                else:
                    result["steps"].append({
                        "step": f"资源 {resource}",
                        "status": "error",
                        "message": f"HTTP {response.getcode()}"
                    })
            except Exception as e:
                result["steps"].append({
                    "step": f"资源 {resource}",
                    "status": "error",
                    "message": str(e)
                })
        
        # 综合结果
        all_success = all(s["status"] == "success" for s in result["steps"])
        result["overall"] = "success" if all_success else "partial"
        
        return result
    
    def deploy(self) -> dict:
        """执行完整部署流程"""
        print("=" * 60)
        print("GitHub Pages部署流程")
        print("=" * 60)
        print(f"用户名: {self.username}")
        print(f"仓库名: {self.repo_name}")
        print(f"目标URL: {self.base_url}")
        print()
        
        # 步骤1: 检查环境
        print("步骤1: 检查环境...")
        if not self.check_git_installed():
            return {"status": "failed", "message": "Git未安装"}
        
        self.check_git_config()
        use_gh_cli = self.check_gh_cli_installed()
        
        # 步骤2: 准备部署文件
        print("\n步骤2: 准备部署文件...")
        if not self.prepare_deploy_files():
            return {"status": "failed", "message": "部署文件准备失败"}
        
        # 步骤3: 创建GitHub仓库
        print("\n步骤3: 创建GitHub仓库...")
        if use_gh_cli:
            if not self.create_github_repo():
                print("[WARN] 无法自动创建仓库，请手动创建")
        else:
            print("[INFO] 需要手动创建仓库: https://github.com/new")
        
        # 步骤4: 设置Git仓库
        print("\n步骤4: 设置Git仓库...")
        if not self.setup_git_repo():
            return {"status": "failed", "message": "Git仓库设置失败"}
        
        # 步骤5: 提交并推送
        print("\n步骤5: 提交并推送...")
        if not self.commit_and_push():
            return {"status": "failed", "message": "推送失败"}
        
        # 步骤6: 配置GitHub Pages
        print("\n步骤6: 配置GitHub Pages...")
        if use_gh_cli:
            self.configure_pages()
        
        # 步骤7: 验证部署
        print("\n步骤7: 验证部署...")
        verify_result = self.verify_deployment()
        
        # 输出结果
        print("\n" + "=" * 60)
        if verify_result["overall"] == "success":
            print("部署成功!")
            print(f"访问地址: {self.base_url}")
        else:
            print("部署完成，但部分验证未通过")
        
        return verify_result


def main():
    """主函数"""
    # 默认配置
    username = "xuyb02"
    repo_name = "fbxineng"
    
    # 检查参数
    if len(sys.argv) >= 2:
        username = sys.argv[1]
    if len(sys.argv) >= 3:
        repo_name = sys.argv[2]
    
    # 创建部署器
    deployer = GitHubPagesDeployer(username, repo_name)
    
    # 执行部署
    result = deployer.deploy()
    
    # 保存结果
    result_file = "github_pages_deploy_result.json"
    with open(result_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f"\n部署结果已保存到: {result_file}")


if __name__ == "__main__":
    main()