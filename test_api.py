import requests
import json

BASE_URL = "http://localhost:8080"

def test_model_info():
    print("测试模型信息API...")
    try:
        response = requests.get(f"{BASE_URL}/api/model-info")
        print(f"状态码: {response.status_code}")
        print(f"响应: {response.json()}")
        return True
    except Exception as e:
        print(f"错误: {e}")
        return False

def test_hopkinson_analysis():
    print("\n测试霍普金森分析API...")
    try:
        data = {
            "aerogel_ratio": 0.3,
            "concrete_ratio": 0.7,
            "porosity": 0.2,
            "strain_rate": 1000,
            "pressure": 40,
            "has_transmitted_wave": True,
            "auto_detect_transmitted": True
        }
        response = requests.post(f"{BASE_URL}/api/analyze/hopkinson", data=data)
        print(f"状态码: {response.status_code}")
        result = response.json()
        if result.get("status") == "success":
            data = result.get("data", {})
            print(f"分析方法: {data.get('analysis_method')}")
            print(f"平台应力: {data.get('plateau_stress')} MPa")
            print(f"吸能强度: {data.get('energy_absorption')} J/cm3")
        else:
            print(f"响应: {result}")
        return True
    except Exception as e:
        print(f"错误: {e}")
        return False

def test_simulation():
    print("\n测试数字孪生模拟API...")
    try:
        data = {
            "aerogel_ratio": 0.3,
            "concrete_ratio": 0.7,
            "porosity": 0.2,
            "strain_rate": 500,
            "pressure": 40,
            "duration": 200e-6
        }
        response = requests.post(f"{BASE_URL}/api/simulation/run", data=data)
        print(f"状态码: {response.status_code}")
        result = response.json()
        print(f"状态: {result.get('status')}")
        if result.get("status") == "success":
            simulation = result.get("simulation", {})
            waveform_data = simulation.get("waveform_sequence", [])
            print(f"波数: {len(waveform_data)}")
        return True
    except Exception as e:
        print(f"错误: {e}")
        return False

def test_batch_analysis():
    print("\n测试批量处理API...")
    try:
        requests_data = json.dumps([
            {"aerogel_ratio": 0.3, "concrete_ratio": 0.7, "porosity": 0.2, "pressure": 40},
            {"aerogel_ratio": 0.4, "concrete_ratio": 0.6, "porosity": 0.3, "pressure": 50}
        ])
        data = {
            "requests": requests_data,
            "api_key": "test_key"
        }
        response = requests.post(f"{BASE_URL}/api/batch/analyze", data=data)
        print(f"状态码: {response.status_code}")
        result = response.json()
        print(f"任务数: {result.get('total_tasks')}")
        print(f"任务ID: {result.get('task_ids')}")
        return True
    except Exception as e:
        print(f"错误: {e}")
        return False

def test_task_status():
    print("\n测试任务状态API...")
    try:
        response = requests.get(f"{BASE_URL}/api/task/status", params={"all": True})
        print(f"状态码: {response.status_code}")
        result = response.json()
        print(f"任务数量: {len(result.get('tasks', {}))}")
        return True
    except Exception as e:
        print(f"错误: {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("霍普金森压杆实验系统 - API功能测试")
    print("=" * 60)
    
    results = []
    results.append(("模型信息", test_model_info()))
    results.append(("霍普金森分析", test_hopkinson_analysis()))
    results.append(("数字孪生模拟", test_simulation()))
    results.append(("批量处理", test_batch_analysis()))
    results.append(("任务状态", test_task_status()))
    
    print("\n" + "=" * 60)
    print("测试结果汇总:")
    print("=" * 60)
    passed = 0
    for name, success in results:
        status = "OK" if success else "FAIL"
        print(f"{name}: {status}")
        if success:
            passed += 1
    
    print("\n总测试数: %d, 通过: %d, 失败: %d" % (len(results), passed, len(results) - passed))