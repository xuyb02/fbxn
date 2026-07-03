#!/usr/bin/env python3
"""
GitHub Pages网站访问验证工具
用于访问和验证部署到GitHub Pages的材料性能分析系统
"""

import requests
import json
import time
from typing import Dict, List, Optional


class GitHubPagesAccessor:
    """GitHub Pages网站访问器"""
    
    def __init__(self, username: str, repo_name: str):
        self.username = username
        self.repo_name = repo_name
        self.base_url = f"https://{username}.github.io/{repo_name}"
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
    
    def get_base_url(self) -> str:
        """获取GitHub Pages基础URL"""
        return self.base_url
    
    def check_site_status(self) -> Dict[str, any]:
        """检查网站是否可访问"""
        try:
            response = self.session.get(self.base_url, timeout=10)
            return {
                "status": "success",
                "status_code": response.status_code,
                "accessible": response.status_code == 200,
                "content_length": len(response.content),
                "encoding": response.encoding
            }
        except requests.exceptions.RequestException as e:
            return {
                "status": "error",
                "error": str(e),
                "accessible": False
            }
    
    def fetch_html(self) -> Optional[str]:
        """获取网站HTML内容"""
        try:
            response = self.session.get(self.base_url, timeout=10)
            if response.status_code == 200:
                return response.text
            return None
        except requests.exceptions.RequestException:
            return None
    
    def check_resource(self, resource_path: str) -> Dict[str, any]:
        """检查单个资源文件是否可访问"""
        url = f"{self.base_url}/{resource_path}"
        try:
            response = self.session.get(url, timeout=10)
            return {
                "url": url,
                "status_code": response.status_code,
                "accessible": response.status_code == 200,
                "content_length": len(response.content)
            }
        except requests.exceptions.RequestException as e:
            return {
                "url": url,
                "status_code": None,
                "accessible": False,
                "error": str(e)
            }
    
    def check_all_resources(self) -> List[Dict[str, any]]:
        """检查所有关键资源文件"""
        resources = [
            "style.css",
            "script.js",
            "twin_sliders.js",
            "file_upload.js",
            "hopkinson_analysis.js"
        ]
        
        results = []
        for resource in resources:
            result = self.check_resource(resource)
            results.append(result)
        
        return results
    
    def parse_html_structure(self, html_content: str) -> Dict[str, any]:
        """解析HTML结构，提取关键信息"""
        if not html_content:
            return {}
        
        import re
        
        # 提取页面标题
        title_match = re.search(r'<title>(.*?)</title>', html_content, re.IGNORECASE)
        title = title_match.group(1).strip() if title_match else None
        
        # 提取脚本引用
        script_pattern = r'<script[^>]*src=["\']([^"\']+)["\'][^>]*>'
        scripts = re.findall(script_pattern, html_content)
        
        # 提取样式引用
        style_pattern = r'<link[^>]*href=["\']([^"\']+)["\'][^>]*>'
        styles = re.findall(style_pattern, html_content)
        
        # 提取标签页
        tab_pattern = r'data-tab=["\']([^"\']+)["\']'
        tabs = re.findall(tab_pattern, html_content)
        
        return {
            "title": title,
            "scripts_count": len(scripts),
            "scripts": scripts,
            "styles_count": len(styles),
            "styles": styles,
            "tabs_count": len(tabs),
            "tabs": tabs
        }
    
    def validate_deployment(self) -> Dict[str, any]:
        """执行完整的部署验证"""
        print("=" * 60)
        print("GitHub Pages部署验证")
        print("=" * 60)
        print(f"目标网站: {self.base_url}")
        print()
        
        # 1. 检查网站状态
        print("1. 检查网站状态...")
        site_status = self.check_site_status()
        if site_status["accessible"]:
            print(f"   [OK] 网站可访问 (HTTP {site_status['status_code']})")
            print(f"   [INFO] 内容大小: {site_status['content_length']} 字节")
        else:
            print(f"   [FAIL] 网站不可访问: {site_status.get('error', '未知错误')}")
            return {"overall": "failed", "details": site_status}
        
        # 2. 获取HTML内容
        print("\n2. 获取HTML内容...")
        html_content = self.fetch_html()
        if html_content:
            print(f"   [OK] HTML内容获取成功")
        else:
            print(f"   [FAIL] HTML内容获取失败")
            return {"overall": "failed", "details": {"error": "无法获取HTML"}}
        
        # 3. 解析HTML结构
        print("\n3. 解析HTML结构...")
        html_structure = self.parse_html_structure(html_content)
        print(f"   [INFO] 页面标题: {html_structure.get('title', '未找到')}")
        print(f"   [INFO] 脚本数量: {html_structure.get('scripts_count', 0)}")
        print(f"   [INFO] 样式数量: {html_structure.get('styles_count', 0)}")
        print(f"   [INFO] 标签页: {', '.join(html_structure.get('tabs', []))}")
        
        # 4. 检查资源文件
        print("\n4. 检查资源文件...")
        resources_status = self.check_all_resources()
        
        accessible_count = sum(1 for r in resources_status if r["accessible"])
        total_count = len(resources_status)
        
        for resource in resources_status:
            status_icon = "[OK]" if resource["accessible"] else "[FAIL]"
            print(f"   {status_icon} {resource['url']}")
            if not resource["accessible"]:
                print(f"        状态码: {resource['status_code']}")
        
        # 5. 综合评估
        print("\n" + "=" * 60)
        if accessible_count == total_count:
            print("验证结果: [PASS] 所有资源正常")
            return {
                "overall": "success",
                "site_status": site_status,
                "html_structure": html_structure,
                "resources_status": resources_status
            }
        else:
            print(f"验证结果: [WARN] 部分资源不可用 ({accessible_count}/{total_count})")
            return {
                "overall": "partial",
                "site_status": site_status,
                "html_structure": html_structure,
                "resources_status": resources_status
            }


def main():
    """主函数"""
    # GitHub Pages配置
    username = "xuyb02"
    repo_name = "fbxineng"
    
    # 创建访问器
    accessor = GitHubPagesAccessor(username, repo_name)
    
    print(f"正在访问 GitHub Pages: {accessor.get_base_url()}")
    print("如果网站尚未部署，请先执行部署流程")
    print()
    
    # 执行验证
    result = accessor.validate_deployment()
    
    # 保存验证结果
    result_file = "github_pages_validation.json"
    with open(result_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f"\n验证结果已保存到: {result_file}")


if __name__ == "__main__":
    main()