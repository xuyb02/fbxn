from fastapi import FastAPI, UploadFile, File, Form
import dashscope
from dashscope import MultiModalConversation, Generation
import json

app = FastAPI()
dashscope.api_key = "YOUR_DASHSCOPE_API_KEY" # 替换为您的阿里云API Key

# 1. 结合 qwen-vl 进行形貌与成分关联分析
@app.post("/api/analyze/morphology")
async def analyze_morphology(
    composition: str = Form(...),  # 前端传过来的当前配比JSON字符串
    file: UploadFile = File(...)   # 上传的SEM形貌图片
):
    # 暂存图片到本地或OSS
    image_path = f"/tmp/{file.filename}"
    with open(image_path, "wb") as f:
        f.write(await file.read())
        
    prompt = f"""
    你是一位材料科学家。请分析这张多孔缓冲材料的SEM形貌照片。
    当前材料的配比成分如下：{composition}。
    请结合图像，完成以下任务：
    1. 描述孔隙结构特征（孔径大小、壁厚、开闭孔状态）。
    2. 分析当前的成分配比如何影响了这一形貌的形成（找关联性）。
    3. 针对目前的形貌缺陷，提出配比或工艺的改进建议。
    """
    
    # 调用通义千问多模态大模型
    messages = [
        {
            "role": "user",
            "content": [
                {"image": f"file://{image_path}"},
                {"text": prompt}
            ]
        }
    ]
    response = MultiModalConversation.call(model='qwen-vl-plus', messages=messages) # 可根据2026最新具体模型名微调
    return {"status": "success", "analysis": response.output.choices[0].message.content}

# 2. 利用 qwen3.7-plus 进行配比智能推理优化
@app.post("/api/optimize/ratio")
async def optimize_ratio(target_properties: dict, algorithm_suggestions: list):
    prompt = f"""
    任务：优化多孔缓冲材料配比。
    设计目标：{json.dumps(target_properties)}
    传统贝叶斯优化算法给出的候选配比方案：{json.dumps(algorithm_suggestions)}
    
    请利用你的材料学知识库，对这些算法推荐的配比进行可行性评估，排除不符合物理/化学规律的配比，
    并输出综合决策后推荐的最终配比，同时详细解释原因。
    """
    
    response = Generation.call(
        model='qwen3.7-plus',
        prompt=prompt,
        result_format='message'
    )
    return {"optimized_result": response.output.choices[0].message.content}