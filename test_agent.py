import asyncio
from playwright.async_api import async_playwright
import os
import json

BASE_URL = "http://localhost:8080"
TEST_RESULTS = []

def log_result(test_name, success, message=""):
    status = "PASS" if success else "FAIL"
    TEST_RESULTS.append({"name": test_name, "status": status, "message": message})
    print(f"[{status}] {test_name}: {message}")

async def test_hopkinson_file_upload(page):
    print("\n" + "="*60)
    print("测试1: 霍普金森压杆数据模块 - 文件上传功能")
    print("="*60)
    
    try:
        await page.goto(BASE_URL, wait_until='domcontentloaded', timeout=15000)
        await page.click('text=霍普金森压杆')
        await page.wait_for_timeout(500)
        
        csv_file = os.path.join(os.path.dirname(__file__), "test_data.csv")
        if not os.path.exists(csv_file):
            with open(csv_file, "w") as f:
                f.write("time,voltage1,voltage2\n")
                for i in range(100):
                    f.write(f"{i*1e-6},{0.5+0.2*i/100},{0.3+0.1*i/100}\n")
        
        await page.fill('input[id="aerogel-input"]', '40')
        await page.fill('input[id="concrete-input"]', '60')
        await page.fill('input[id="porosity-input"]', '40')
        await page.wait_for_timeout(300)
        
        await page.set_input_files('input[id="hopkinson-file-input"]', csv_file)
        await page.evaluate('document.getElementById("hopkinson-file-input").dispatchEvent(new Event("change", { bubbles: true }));')
        await page.wait_for_timeout(1000)
        
        file_info = await page.locator('div[id="data-file-info"]').text_content()
        debug_info = await page.evaluate('''
            (function() {
                const dom = {
                    dataFileInfo: document.getElementById("data-file-info"),
                    hopkinsonFileInput: document.getElementById("hopkinson-file-input")
                };
                return {
                    dataFileInfoExists: !!dom.dataFileInfo,
                    dataFileInfoDisplay: dom.dataFileInfo ? dom.dataFileInfo.style.display : 'N/A',
                    dataFileInfoText: dom.dataFileInfo ? dom.dataFileInfo.textContent : 'N/A',
                    inputFilesLength: dom.hopkinsonFileInput ? dom.hopkinsonFileInput.files.length : 'N/A',
                    inputFileName: dom.hopkinsonFileInput && dom.hopkinsonFileInput.files[0] ? dom.hopkinsonFileInput.files[0].name : 'N/A'
                };
            })()
        ''')
        print(f"文件上传调试信息: {json.dumps(debug_info, indent=2)}")
        
        if "test_data.csv" in str(file_info):
            log_result("CSV文件上传", True, "成功识别CSV文件")
        else:
            log_result("CSV文件上传", False, f"文件信息未更新: {file_info}")
            return
        
        await page.click('button:has-text("计算霍普金森响应")')
        await page.wait_for_timeout(3000)
        
        console_logs = await page.evaluate('''
            (function() {
                return window.__consoleLogs || 'Not captured';
            })()
        ''')
        print(f"控制台日志: {console_logs}")
        
        result_panel = await page.locator('div[id="hopkinson-result"]').is_visible()
        
        debug_info = await page.evaluate('''
            (function() {
                const result = document.getElementById("hopkinson-result");
                const loading = document.getElementById("hopkinson-loading");
                return {
                    resultDisplay: result ? result.style.display : 'N/A',
                    loadingDisplay: loading ? loading.style.display : 'N/A',
                    resultInnerHTML: result ? result.innerHTML.substring(0, 200) : 'N/A'
                };
            })()
        ''')
        print(f"分析结果调试信息: {json.dumps(debug_info, indent=2)}")
        
        if result_panel:
            log_result("波形分析执行", True, "分析结果面板显示")
        else:
            log_result("波形分析执行", False, "分析结果面板未显示")
            
    except Exception as e:
        log_result("霍普金森文件上传测试", False, f"异常: {str(e)}")

async def test_twin_slider_interaction(page):
    print("\n" + "="*60)
    print("测试2: 数字孪生 - 数据条交互")
    print("="*60)
    
    try:
        await page.click('text=数字孪生')
        await page.wait_for_timeout(2000)
        
        await page.wait_for_selector('input[id="twin-aerogel"]')
        
        errors = await page.evaluate('''
            (function() {
                const errors = [];
                window.addEventListener('error', function(e) {
                    errors.push(e.message + ' at ' + e.filename + ':' + e.lineno);
                });
                window.__errors = errors;
                return 'Error listener installed';
            })()
        ''')
        
        await page.wait_for_timeout(500)
        
        errors = await page.evaluate('window.__errors || []')
        print(f"页面错误: {errors}")
        
        await page.wait_for_timeout(1000)
        
        console_logs = await page.evaluate('''
            (function() {
                const logs = [];
                const originalLog = console.log;
                console.log = function(...args) {
                    logs.push(args.map(arg => typeof arg === 'object' ? JSON.stringify(arg) : String(arg)).join(' '));
                    originalLog.apply(console, args);
                };
                window.__twinLogs = logs;
                return 'Logger installed';
            })()
        ''')
        
        await page.evaluate('document.getElementById("twin-aerogel").dispatchEvent(new Event("input", { bubbles: true }));')
        await page.wait_for_timeout(500)
        
        logs = await page.evaluate('window.__twinLogs || []')
        print(f"控制台日志: {logs}")
        
        twinSystemStatus = await page.evaluate('''
            (function() {
                try {
                    return {
                        TwinSystemExists: typeof TwinSystem !== 'undefined',
                        isInitialized: TwinSystem ? TwinSystem.isInitialized() : 'N/A'
                    };
                } catch(e) {
                    return { error: e.message };
                }
            })()
        ''')
        print(f"TwinSystem状态: {json.dumps(twinSystemStatus)}")
        
        debug_info = await page.evaluate('''
            (function() {
                const slider = document.getElementById('twin-aerogel');
                const val = document.getElementById('twin-aerogel-val');
                const concreteSlider = document.getElementById('twin-concrete');
                
                return {
                    sliderExists: !!slider,
                    valExists: !!val,
                    sliderValue: slider ? slider.value : 'N/A',
                    valText: val ? val.textContent : 'N/A',
                    concreteSliderExists: !!concreteSlider,
                    concreteSliderValue: concreteSlider ? concreteSlider.value : 'N/A'
                };
            })()
        ''')
        
        print(f"调试信息: {json.dumps(debug_info, indent=2)}")
        
        initial_value = debug_info['valText']
        print(f"初始气凝胶比例显示: {initial_value}")
        
        await page.evaluate('''
            (function() {
                const slider = document.getElementById("twin-aerogel");
                if (slider) {
                    slider.value = "65";
                    const inputEvent = new Event("input", { bubbles: true, cancelable: true });
                    const changeEvent = new Event("change", { bubbles: true, cancelable: true });
                    slider.dispatchEvent(inputEvent);
                    slider.dispatchEvent(changeEvent);
                }
            })()
        ''')
        await page.wait_for_timeout(1000)
        
        new_value = await page.evaluate('document.getElementById("twin-aerogel-val").textContent')
        print(f"修改后气凝胶比例显示: {new_value}")
        
        if "65%" in str(new_value):
            log_result("气凝胶比例更新", True, f"值从 {initial_value} 更新为 {new_value}")
        else:
            log_result("气凝胶比例更新", False, f"值未正确更新: 期望 '65%', 实际 '{new_value}'")
        
        await page.evaluate('''
            const slider = document.getElementById("twin-aerogel");
            slider.value = "40";
            slider.dispatchEvent(new Event("input", { bubbles: true }));
        ''')
        await page.wait_for_timeout(500)
        
        await page.evaluate('''
            const slider = document.getElementById("twin-concrete");
            slider.value = "70";
            slider.dispatchEvent(new Event("input", { bubbles: true }));
        ''')
        await page.wait_for_timeout(500)
        
        concrete_val = await page.evaluate('document.getElementById("twin-concrete-val").textContent')
        if "70%" in str(concrete_val):
            log_result("混凝土比例更新", True, f"值更新为 {concrete_val}")
        else:
            log_result("混凝土比例更新", False, f"值未正确更新: {concrete_val}")
            
        await page.evaluate('''
            const slider = document.getElementById("twin-porosity");
            slider.value = "50";
            slider.dispatchEvent(new Event("input", { bubbles: true }));
        ''')
        await page.wait_for_timeout(500)
        
        porosity_val = await page.evaluate('document.getElementById("twin-porosity-val").textContent')
        if "50%" in str(porosity_val):
            log_result("孔隙率更新", True, f"值更新为 {porosity_val}")
        else:
            log_result("孔隙率更新", False, f"值未正确更新: {porosity_val}")
            
    except Exception as e:
        log_result("数字孪生滑块测试", False, f"异常: {str(e)}")

async def test_morphology_image_editor(page):
    print("\n" + "="*60)
    print("测试3: 形貌分析 - 图像编辑功能")
    print("="*60)
    
    try:
        await page.click('text=形貌分析')
        await page.wait_for_timeout(500)
        
        test_image = os.path.join(os.path.dirname(__file__), "test_image.png")
        if not os.path.exists(test_image):
            from PIL import Image
            img = Image.new('RGB', (100, 100), color='gray')
            img.save(test_image)
        
        await page.set_input_files('input[id="image-upload"]', test_image)
        await page.wait_for_timeout(1000)
        
        preview_container = await page.locator('div[id="image-preview-container"]').is_visible()
        if preview_container:
            log_result("图像上传预览", True, "图像预览容器显示")
        else:
            log_result("图像上传预览", False, "图像预览容器未显示")
            return
        
        crop_btn = await page.locator('button[id="crop-btn"]').is_visible()
        rotate_btn = await page.locator('button[id="rotate-btn"]').is_visible()
        annotate_btn = await page.locator('button[id="annotate-btn"]').is_visible()
        
        if crop_btn:
            log_result("裁剪按钮存在", True, "裁剪功能可用")
        else:
            log_result("裁剪按钮存在", False, "裁剪功能不可用")
            
        if rotate_btn:
            log_result("旋转按钮存在", True, "旋转功能可用")
        else:
            log_result("旋转按钮存在", False, "旋转功能不可用")
            
        if annotate_btn:
            log_result("标注按钮存在", True, "标注功能可用")
        else:
            log_result("标注按钮存在", False, "标注功能不可用")
            
    except Exception as e:
        log_result("形貌分析图像编辑测试", False, f"异常: {str(e)}")

async def main():
    print("=" * 60)
    print("智能体自动化测试 - 霍普金森压杆实验系统")
    print("=" * 60)
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        page.set_default_timeout(10000)
        
        await test_hopkinson_file_upload(page)
        await test_twin_slider_interaction(page)
        await test_morphology_image_editor(page)
        
        await browser.close()
    
    print("\n" + "=" * 60)
    print("测试结果汇总:")
    print("=" * 60)
    passed = sum(1 for r in TEST_RESULTS if r["status"] == "PASS")
    failed = len(TEST_RESULTS) - passed
    
    for result in TEST_RESULTS:
        print(f"{result['name']}: {result['status']}")
        if result['message']:
            print(f"  详情: {result['message']}")
    
    print(f"\n总测试数: {len(TEST_RESULTS)}, 通过: {passed}, 失败: {failed}")
    
    if failed > 0:
        exit(1)

if __name__ == "__main__":
    asyncio.run(main())
