from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import dashscope
from dashscope import MultiModalConversation, Generation
import json
import os
import uuid
import numpy as np
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, Matern, DotProduct
from scipy.optimize import minimize
from scipy.signal import butter, filtfilt
from PIL import Image
import io
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
import asyncio
from datetime import datetime
import pandas as pd
import PyPDF2

@dataclass
class SHPBConfig:
    incident_bar_length: float = 2100  
    transmitted_bar_length: float = 1800  
    absorption_bar_length: float = 500  
    bar_diameter: float = 50  
    specimen_length: float = 20  
    elastic_modulus: float = 240e3  
    wave_speed: float = 5580  
    impedance: float = 4.35e7  
    strain_gauge_position: float = 500  

SHPB_CONFIG = SHPBConfig()

class SignalProcessor:
    @staticmethod
    def butter_lowpass(cutoff, fs, order=4):
        nyq = 0.5 * fs
        normal_cutoff = cutoff / nyq
        b, a = butter(order, normal_cutoff, btype='low', analog=False)
        return b, a
    
    @staticmethod
    def lowpass_filter(data, cutoff=10000, fs=1e6):
        b, a = SignalProcessor.butter_lowpass(cutoff, fs)
        return filtfilt(b, a, data)
    
    @staticmethod
    def baseline_correct(data):
        baseline = np.mean(data[:100])
        return data - baseline
    
    @staticmethod
    def generate_half_sine_pulse(duration, amplitude, fs=1e6):
        t = np.linspace(0, duration, int(duration * fs))
        return amplitude * np.sin(np.pi * t / duration) * (t >= 0) * (t <= duration)
    
    @staticmethod
    def generate_trapezoidal_pulse(rise_time, plateau_time, fall_time, amplitude, fs=1e6):
        t_total = rise_time + plateau_time + fall_time
        t = np.linspace(0, t_total, int(t_total * fs))
        pulse = np.zeros_like(t)
        
        rise_mask = (t >= 0) & (t < rise_time)
        plateau_mask = (t >= rise_time) & (t < rise_time + plateau_time)
        fall_mask = (t >= rise_time + plateau_time) & (t <= t_total)
        
        pulse[rise_mask] = amplitude * t[rise_mask] / rise_time
        pulse[plateau_mask] = amplitude
        pulse[fall_mask] = amplitude * (1 - (t[fall_mask] - rise_time - plateau_time) / fall_time)
        
        return pulse, t
    
    @staticmethod
    def simulate_waveforms(pressure, aerogel_ratio, concrete_ratio, porosity, strain_rate=1000):
        fs = 1e6
        rise_time = 20e-6
        plateau_time = 60e-6
        fall_time = 20e-6
        
        incident_amplitude = pressure / SHPB_CONFIG.elastic_modulus * 50
        
        incident_pulse, t = SignalProcessor.generate_trapezoidal_pulse(
            rise_time, plateau_time, fall_time, incident_amplitude, fs
        )
        
        mixture_modulus = aerogel_ratio * (50 * (1 - porosity) + 1 * porosity) + \
                         concrete_ratio * (30000 * (1 - porosity) + 100 * porosity)
        mixture_density = aerogel_ratio * (150 * (1 - porosity) + 10 * porosity) + \
                         concrete_ratio * (2400 * (1 - porosity) + 200 * porosity)
        
        specimen_wave_speed = np.sqrt(mixture_modulus * 1e6 / mixture_density)
        specimen_impedance = mixture_density * specimen_wave_speed
        
        bar_impedance = SHPB_CONFIG.impedance
        
        R = (specimen_impedance - bar_impedance) / (specimen_impedance + bar_impedance)
        T = 2 * specimen_impedance / (specimen_impedance + bar_impedance)
        
        reflected_pulse = R * incident_pulse
        transmitted_pulse = T * incident_pulse
        
        strain_rate_effect = 1 + 0.0001 * (strain_rate - 1000)
        transmitted_pulse *= strain_rate_effect
        
        incident_pulse = SignalProcessor.lowpass_filter(incident_pulse)
        reflected_pulse = SignalProcessor.lowpass_filter(reflected_pulse)
        transmitted_pulse = SignalProcessor.lowpass_filter(transmitted_pulse)
        
        incident_pulse = SignalProcessor.baseline_correct(incident_pulse)
        reflected_pulse = SignalProcessor.baseline_correct(reflected_pulse)
        transmitted_pulse = SignalProcessor.baseline_correct(transmitted_pulse)
        
        return {
            'incident': incident_pulse.tolist(),
            'reflected': reflected_pulse.tolist(),
            'transmitted': transmitted_pulse.tolist(),
            'time': t.tolist(),
            'sampling_rate': fs
        }
    
    @staticmethod
    def calculate_stress_strain_three_wave(incident, reflected, transmitted, time, config=SHPB_CONFIG):
        incident = np.array(incident)
        reflected = np.array(reflected)
        transmitted = np.array(transmitted)
        time = np.array(time)
        
        A0 = np.pi * (config.bar_diameter / 2000)**2
        As = A0
        
        stress = config.elastic_modulus * (A0 / As) * transmitted
        
        strain_rate = -2 * config.wave_speed / (config.specimen_length / 1000) * reflected
        
        strain = np.cumsum(strain_rate) * (time[1] - time[0])
        
        energy_absorption = np.trapz(np.abs(stress * 1e6), np.abs(strain)) / 1e6
        
        return {
            'stress': stress.tolist(),
            'strain': strain.tolist(),
            'strain_rate': strain_rate.tolist(),
            'energy_absorption': round(float(energy_absorption), 3),
            'time': time.tolist()
        }
    
    @staticmethod
    def calculate_stress_strain_missing_transmitted(incident, reflected, time, config=SHPB_CONFIG):
        incident = np.array(incident)
        reflected = np.array(reflected)
        time = np.array(time)
        
        A0 = np.pi * (config.bar_diameter / 2000)**2
        As = A0
        
        stress = config.elastic_modulus * (A0 / As) * (incident + reflected)
        
        strain_rate = -2 * config.wave_speed / (config.specimen_length / 1000) * reflected
        
        strain = np.cumsum(strain_rate) * (time[1] - time[0])
        
        energy_absorption = np.trapz(np.abs(stress * 1e6), np.abs(strain)) / 1e6
        
        return {
            'stress': stress.tolist(),
            'strain': strain.tolist(),
            'strain_rate': strain_rate.tolist(),
            'energy_absorption': round(float(energy_absorption), 3),
            'time': time.tolist(),
            'method': 'one_wave_approximation',
            'confidence_degradation': 0.25
        }
    
    @staticmethod
    def detect_transmitted_wave(transmitted, snr_threshold=3.0):
        transmitted = np.array(transmitted)
        if len(transmitted) == 0:
            return {'detected': False, 'snr': 0, 'reason': '无透射波数据'}
        
        noise_region = transmitted[:len(transmitted) // 4]
        signal_region = transmitted[len(transmitted) // 4 : 3 * len(transmitted) // 4]
        
        noise_std = np.std(noise_region)
        signal_max = np.max(np.abs(signal_region))
        
        if noise_std < 1e-10:
            snr = float('inf') if signal_max > 1e-10 else 0
        else:
            snr = signal_max / noise_std
        
        detected = bool(snr >= snr_threshold)
        
        if not detected:
            reason = f'信噪比不足 (SNR={snr:.2f} < {snr_threshold})'
        else:
            reason = f'检测到有效透射波信号 (SNR={snr:.2f})'
        
        return {
            'detected': detected,
            'snr': round(float(snr), 2),
            'snr_threshold': snr_threshold,
            'reason': reason
        }
    
    @staticmethod
    def evaluate_energy_absorption_effect(result, transmitted_detection):
        ea = result.get('energy_absorption', 0)
        plateau_stress = result.get('plateau_stress', 0)
        
        if not transmitted_detection['detected']:
            return {
                'conclusion': '该材料在当前实验条件范围内具有较好吸能效果',
                'basis': [
                    f'透射波信号未检测到（SNR={transmitted_detection["snr"]:.2f} < {transmitted_detection["snr_threshold"]}）',
                    f'大部分冲击能量被材料吸收，导致透射波幅值显著衰减',
                    f'计算得到的能量吸收值：{ea} J/cm³',
                    f'计算得到的平台应力：{plateau_stress} MPa'
                ],
                'confidence': round(max(0.6, 0.8 - transmitted_detection['snr_threshold'] / 10), 2),
                'level': 'good'
            }
        
        if ea >= 50:
            level = 'excellent'
            conclusion = '该材料具有优秀的吸能效果'
        elif ea >= 30:
            level = 'good'
            conclusion = '该材料具有良好的吸能效果'
        elif ea >= 15:
            level = 'moderate'
            conclusion = '该材料具有中等吸能效果'
        else:
            level = 'poor'
            conclusion = '该材料吸能效果较差'
        
        return {
            'conclusion': conclusion,
            'basis': [
                f'能量吸收值：{ea} J/cm³',
                f'平台应力：{plateau_stress} MPa',
                f'透射波SNR：{transmitted_detection["snr"]:.2f}'
            ],
            'confidence': result.get('model_confidence', 0.7),
            'level': level
        }

class AgentPipeline:
    def __init__(self, api_key: str):
        self.api_key = api_key
    
    def llm_preprocess_data(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        prompt = f"""
        你是一位材料科学数据预处理专家。请对以下霍普金森压杆实验原始数据进行预处理分析：
        
        原始数据：
        {json.dumps(raw_data, indent=2)}
        
        请完成以下预处理任务：
        1. 数据质量评估：检查数据完整性、噪声水平、异常值
        2. 基线校正建议：评估是否需要基线校正及校正方法
        3. 滤波参数建议：推荐合适的滤波频率和方法
        4. 数据标准化：给出标准化/归一化建议
        5. 缺失数据处理：如果存在缺失数据，提出处理方案
        
        请以JSON格式输出，包含以下字段：quality_score, noise_level, requires_baseline_correction, filter_suggestion, normalization_method, anomaly_detection, preprocessing_summary。
        """
        
        messages = [{"role": "user", "content": prompt}]
        
        try:
            response = Generation.call(
                model=MODEL_TEXT,
                messages=messages,
                api_key=self.api_key
            )
            content = response.output.choices[0].message.content
            try:
                return json.loads(content)
            except:
                return {
                    "quality_score": 0.7,
                    "noise_level": "medium",
                    "requires_baseline_correction": True,
                    "filter_suggestion": "建议使用10kHz低通滤波",
                    "normalization_method": "min-max归一化",
                    "anomaly_detection": "未检测到明显异常值",
                    "preprocessing_summary": content
                }
        except Exception as e:
            return {
                "quality_score": 0.5,
                "noise_level": "unknown",
                "requires_baseline_correction": True,
                "filter_suggestion": "默认10kHz低通滤波",
                "normalization_method": "z-score标准化",
                "anomaly_detection": "自动检测",
                "preprocessing_summary": f"LLM预处理分析失败: {str(e)}"
            }
    
    def llm_feature_extraction(self, processed_data: Dict[str, Any]) -> Dict[str, Any]:
        prompt = f"""
        你是一位材料科学特征提取专家。请从以下霍普金森压杆实验数据中提取关键特征：
        
        处理后数据：
        {json.dumps(processed_data, indent=2)}
        
        请提取以下特征：
        1. 波形特征：上升时间、峰值、持续时间、衰减系数
        2. 应力-应变特征：弹性模量、屈服强度、平台应力、致密化应变、能量吸收
        3. 动态响应特征：应变率敏感性、加载速率效应
        4. 材料本构特征：拟合本构模型参数建议
        
        请以JSON格式输出，包含以下字段：waveform_features, stress_strain_features, dynamic_features, constitutive_parameters, feature_importance。
        """
        
        messages = [{"role": "user", "content": prompt}]
        
        try:
            response = Generation.call(
                model=MODEL_TEXT,
                messages=messages,
                api_key=self.api_key
            )
            content = response.output.choices[0].message.content
            try:
                return json.loads(content)
            except:
                return {
                    "waveform_features": {"analysis": content},
                    "stress_strain_features": {},
                    "dynamic_features": {},
                    "constitutive_parameters": {},
                    "feature_importance": []
                }
        except Exception as e:
            return {
                "waveform_features": {},
                "stress_strain_features": {},
                "dynamic_features": {},
                "constitutive_parameters": {},
                "feature_importance": [],
                "error": str(e)
            }
    
    def llm_result_analysis(self, hopkinson_result: Dict[str, Any], features: Dict[str, Any]) -> str:
        prompt = f"""
        你是一位资深材料科学研究专家。请对以下霍普金森压杆实验结果进行深入分析：
        
        实验结果：
        {json.dumps(hopkinson_result, indent=2)}
        
        提取的特征：
        {json.dumps(features, indent=2)}
        
        请完成以下分析任务：
        1. 能量吸收机制分析：解释材料吸收冲击能量的物理机制
        2. 配比-性能关联性：分析气凝胶/混凝土配比与吸能性能的关系
        3. 孔隙结构影响：评估孔隙率和孔径大小对吸能性能的影响
        4. 应变率效应：分析应变率对材料动态响应的影响
        5. 实验可靠性评估：评估实验数据的可靠性和置信度
        6. 优化建议：提出改进材料吸能性能的具体建议
        
        请用专业、详细的中文回答。
        """
        
        messages = [{"role": "user", "content": prompt}]
        
        try:
            response = Generation.call(
                model=MODEL_TEXT,
                messages=messages,
                api_key=self.api_key
            )
            return response.output.choices[0].message.content
        except Exception as e:
            return f"LLM结果分析失败: {str(e)}"
    
    def llm_generate_report(self, pipeline_data: Dict[str, Any]) -> str:
        prompt = f"""
        你是一位专业的材料分析报告撰写专家。请根据以下完整的分析数据生成一份专业的分析报告：
        
        智能体分析流水线数据：
        {json.dumps(pipeline_data, indent=2)}
        
        报告要求：
        1. 结构清晰，包含摘要、引言、实验方法、结果分析、讨论、结论与建议等部分
        2. 使用专业术语，数据准确
        3. 提供详细的图表建议
        4. 明确各参数对吸能性能的影响权重
        5. 输出格式为Markdown
        
        请用中文撰写，内容详细、专业。
        """
        
        messages = [{"role": "user", "content": prompt}]
        
        try:
            response = Generation.call(
                model=MODEL_TEXT,
                messages=messages,
                api_key=self.api_key
            )
            return response.output.choices[0].message.content
        except Exception as e:
            return f"LLM报告生成失败: {str(e)}"
    
    def run_pipeline(self, hopkinson_result: Dict[str, Any]) -> Dict[str, Any]:
        pipeline_data = {
            "timestamp": datetime.now().isoformat(),
            "hopkinson_result": hopkinson_result,
            "preprocessing": {},
            "feature_extraction": {},
            "analysis": "",
            "report": ""
        }
        
        pipeline_data["preprocessing"] = self.llm_preprocess_data(hopkinson_result)
        
        pipeline_data["feature_extraction"] = self.llm_feature_extraction(hopkinson_result)
        
        pipeline_data["analysis"] = self.llm_result_analysis(
            hopkinson_result, 
            pipeline_data["feature_extraction"]
        )
        
        pipeline_data["report"] = self.llm_generate_report(pipeline_data)
        
        return pipeline_data

app = FastAPI(title="有机-无机混合材料吸能分析系统", version="3.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

MODEL_TEXT = "qwen-plus"
MODEL_VL = "qwen-vl-plus"

np.random.seed(42)

hopkinson_data = np.array([
    [0.1, 50, 0.3, 25.5, 0.65],
    [0.15, 60, 0.35, 28.2, 0.68],
    [0.2, 70, 0.4, 31.8, 0.71],
    [0.25, 80, 0.45, 35.2, 0.73],
    [0.3, 90, 0.5, 38.5, 0.75],
    [0.35, 100, 0.55, 41.8, 0.77],
    [0.4, 110, 0.6, 45.2, 0.79],
    [0.45, 120, 0.65, 48.5, 0.81],
    [0.5, 130, 0.7, 51.8, 0.83],
    [0.55, 140, 0.75, 55.2, 0.85],
    [0.6, 150, 0.8, 58.5, 0.87],
    [0.65, 160, 0.85, 61.8, 0.89],
    [0.7, 170, 0.9, 65.2, 0.91],
    [0.75, 180, 0.95, 68.5, 0.93],
    [0.8, 190, 1.0, 71.8, 0.95],
])

energy_model = None

def train_energy_model():
    global energy_model
    X = hopkinson_data[:, :3]
    y = hopkinson_data[:, 3]
    
    kernel = Matern(nu=2.5) + DotProduct(sigma_0=1.0)
    energy_model = GaussianProcessRegressor(
        kernel=kernel,
        n_restarts_optimizer=15,
        alpha=0.1
    )
    energy_model.fit(X, y)

train_energy_model()

def predict_energy_absorption(aerogel_ratio, porosity, pore_size):
    if energy_model is None:
        train_energy_model()
    
    X = np.array([[aerogel_ratio, porosity, pore_size]])
    mean, std = energy_model.predict(X, return_std=True)
    
    return {
        'energy_absorption': round(float(mean[0]), 2),
        'uncertainty': round(float(std[0]), 2),
        'confidence': round(max(0, 1 - std[0] / mean[0]), 2)
    }

def calculate_hopkinson_response(aerogel_ratio, concrete_ratio, porosity, strain_rate=1000):
    aerogel_density = 150 * (1 - porosity) + 10 * porosity
    concrete_density = 2400 * (1 - porosity) + 200 * porosity
    
    mixture_density = aerogel_ratio * aerogel_density + concrete_ratio * concrete_density
    
    aerogel_modulus = 50 * (1 - porosity) + 1 * porosity
    concrete_modulus = 30000 * (1 - porosity) + 100 * porosity
    
    mixture_modulus = aerogel_ratio * aerogel_modulus + concrete_ratio * concrete_modulus
    
    plateau_stress = 0.8 * mixture_modulus * (porosity ** 1.5)
    densification_strain = 0.6 + 0.3 * porosity
    
    energy_absorption = plateau_stress * densification_strain / 1000
    
    strain_rate_effect = 1 + 0.0001 * (strain_rate - 1000)
    
    return {
        'density': round(mixture_density, 2),
        'modulus': round(mixture_modulus, 2),
        'plateau_stress': round(plateau_stress * strain_rate_effect, 2),
        'densification_strain': round(densification_strain, 3),
        'energy_absorption': round(energy_absorption * strain_rate_effect, 3),
        'strain_rate': strain_rate,
        'aerogel_ratio': aerogel_ratio,
        'concrete_ratio': concrete_ratio,
        'porosity': porosity
    }

def fitness_function(x, target_props):
    aerogel_ratio = x[0]
    concrete_ratio = 1 - aerogel_ratio
    porosity = x[1]
    
    result = calculate_hopkinson_response(aerogel_ratio, concrete_ratio, porosity)
    
    weights = {
        'energy_absorption': 0.4,
        'density': 0.3,
        'modulus': 0.15,
        'cost': 0.15
    }
    
    ea_score = abs(result['energy_absorption'] - target_props.get('energy_absorption', 50)) / 100
    density_score = abs(result['density'] - target_props.get('density', 500)) / 1000
    modulus_score = abs(result['modulus'] - target_props.get('modulus', 5000)) / 30000
    cost_score = aerogel_ratio * 0.5
    
    return (ea_score * weights['energy_absorption'] +
            density_score * weights['density'] +
            modulus_score * weights['modulus'] +
            cost_score * weights['cost'])

def bayesian_optimization(target_props, n_iter=25):
    bounds = [(0.1, 0.9), (0.1, 0.8)]
    
    X = np.random.uniform([b[0] for b in bounds], [b[1] for b in bounds], size=(6, len(bounds)))
    y = np.array([fitness_function(x, target_props) for x in X])
    
    kernel = Matern(nu=2.5)
    gp = GaussianProcessRegressor(kernel=kernel, n_restarts_optimizer=10)
    gp.fit(X, y)
    
    best_score = float('inf')
    best_params = None
    
    for _ in range(n_iter):
        def acquisition(x):
            x = x.reshape(1, -1)
            mean, std = gp.predict(x, return_std=True)
            return mean - 0.15 * std
        
        result = minimize(acquisition, X.mean(axis=0), bounds=bounds, method='L-BFGS-B')
        
        new_x = result.x
        new_y = fitness_function(new_x, target_props)
        
        X = np.vstack([X, new_x])
        y = np.append(y, new_y)
        gp.fit(X, y)
        
        if new_y < best_score:
            best_score = new_y
            best_params = new_x
    
    if best_params is None:
        best_params = X[np.argmin(y)]
    
    aerogel_ratio = float(best_params[0])
    concrete_ratio = 1 - aerogel_ratio
    porosity = float(best_params[1])
    
    predicted_props = calculate_hopkinson_response(aerogel_ratio, concrete_ratio, porosity)
    confidence = max(0, min(1, 1 - best_score * 3))
    
    return {
        'aerogel_ratio': round(aerogel_ratio, 4),
        'concrete_ratio': round(concrete_ratio, 4),
        'porosity': round(porosity, 4),
        'predicted_properties': predicted_props,
        'confidence': round(confidence, 2),
        'algorithm': 'Bayesian Optimization',
        'iterations': n_iter,
        'fitness_score': round(best_score, 4)
    }

def analyze_sem_for_pore_size(image_path, composition, api_key):
    text_prompt = f"""
    你是一位材料科学家，专注于多孔材料的SEM形貌分析。
    
    当前材料配比：
    - 气凝胶（有机相）比例：{composition.get('aerogel_ratio', 0.5):.1%}
    - 混凝土（无机相）比例：{composition.get('concrete_ratio', 0.5):.1%}
    
    请分析这张SEM形貌照片，重点提取以下定量参数：
    1. 平均孔径大小（单位：μm）
    2. 孔隙率估算（百分比）
    3. 孔径分布特征（均匀性评估）
    4. 孔壁厚度（单位：μm）
    5. 开闭孔比例
    6. 形貌缺陷描述
    
    请以JSON格式输出，包含以下字段：pore_size_mean, pore_size_std, porosity_estimate, wall_thickness, pore_type_ratio, defects。
    """
    
    messages = [
        {
            "role": "user",
            "content": [
                {"image": f"file://{image_path}"},
                {"text": text_prompt}
            ]
        }
    ]
    
    response = MultiModalConversation.call(model=MODEL_VL, messages=messages, api_key=api_key)
    return response.output.choices[0].message.content

@app.get("/")
async def root():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))

@app.post("/api/analyze/hopkinson")
async def analyze_hopkinson(
    aerogel_ratio: float = Form(...),
    concrete_ratio: float = Form(...),
    porosity: float = Form(...),
    strain_rate: float = Form(1000),
    pressure: float = Form(50),
    has_transmitted_wave: bool = Form(True),
    auto_detect_transmitted: bool = Form(True)
):
    mixture_density = aerogel_ratio * (150 * (1 - porosity) + 10 * porosity) + \
                     concrete_ratio * (2400 * (1 - porosity) + 200 * porosity)
    mixture_modulus = aerogel_ratio * (50 * (1 - porosity) + 1 * porosity) + \
                     concrete_ratio * (30000 * (1 - porosity) + 100 * porosity)
    plateau_stress = 0.8 * mixture_modulus * (porosity ** 1.5)
    densification_strain = 0.6 + 0.3 * porosity
    
    strain_rate_effect = 1 + 0.0001 * (strain_rate - 1000)
    energy_absorption_basic = plateau_stress * densification_strain / 1000 * strain_rate_effect
    
    waveforms = SignalProcessor.simulate_waveforms(
        pressure, aerogel_ratio, concrete_ratio, porosity, strain_rate
    )
    
    transmitted_detection = SignalProcessor.detect_transmitted_wave(waveforms['transmitted'])
    
    use_three_wave = has_transmitted_wave
    if auto_detect_transmitted:
        use_three_wave = transmitted_detection['detected']
    
    if use_three_wave:
        stress_strain = SignalProcessor.calculate_stress_strain_three_wave(
            waveforms['incident'],
            waveforms['reflected'],
            waveforms['transmitted'],
            waveforms['time']
        )
        analysis_method = 'three_wave_method'
        confidence_degradation = 0
    else:
        stress_strain = SignalProcessor.calculate_stress_strain_missing_transmitted(
            waveforms['incident'],
            waveforms['reflected'],
            waveforms['time']
        )
        analysis_method = stress_strain.get('method', 'one_wave_approximation')
        confidence_degradation = stress_strain.get('confidence_degradation', 0.25)
    
    model_prediction = predict_energy_absorption(aerogel_ratio, porosity, plateau_stress / 100)
    
    intermediate_result = {
        'density': round(mixture_density, 2),
        'modulus': round(mixture_modulus, 2),
        'plateau_stress': round(plateau_stress * strain_rate_effect, 2),
        'densification_strain': round(densification_strain, 3),
        'energy_absorption': round(stress_strain['energy_absorption'], 3),
        'strain_rate': strain_rate,
        'aerogel_ratio': aerogel_ratio,
        'concrete_ratio': concrete_ratio,
        'porosity': porosity,
        'pressure': pressure,
        'analysis_method': analysis_method,
        'model_predicted_ea': model_prediction['energy_absorption'],
        'model_uncertainty': model_prediction['uncertainty'],
        'model_confidence': round(max(0, model_prediction['confidence'] - confidence_degradation), 2)
    }
    
    ea_evaluation = SignalProcessor.evaluate_energy_absorption_effect(intermediate_result, transmitted_detection)
    
    result = {
        **intermediate_result,
        'waveforms': waveforms,
        'stress_strain': stress_strain,
        'apparatus_config': {
            'incident_bar_length': SHPB_CONFIG.incident_bar_length,
            'transmitted_bar_length': SHPB_CONFIG.transmitted_bar_length,
            'absorption_bar_length': SHPB_CONFIG.absorption_bar_length,
            'bar_diameter': SHPB_CONFIG.bar_diameter,
            'elastic_modulus': SHPB_CONFIG.elastic_modulus,
            'wave_speed': SHPB_CONFIG.wave_speed,
            'impedance': SHPB_CONFIG.impedance
        },
        'transmitted_detection': transmitted_detection,
        'energy_absorption_evaluation': ea_evaluation,
        'experimental_parameters': {
            'pressure': pressure,
            'strain_rate': strain_rate,
            'aerogel_ratio': aerogel_ratio,
            'concrete_ratio': concrete_ratio,
            'porosity': porosity,
            'auto_detection_used': auto_detect_transmitted,
            'detection_snr': transmitted_detection['snr'],
            'detection_threshold': transmitted_detection['snr_threshold']
        }
    }
    
    return {"status": "success", "data": result}

def parse_data_file(contents, filename, sampling_rate):
    filename_lower = filename.lower()
    
    if filename_lower.endswith('.pdf'):
        return parse_pdf_file(contents, sampling_rate)
    elif filename_lower.endswith('.xlsx') or filename_lower.endswith('.xls'):
        return parse_excel_file(contents, sampling_rate)
    elif filename_lower.endswith('.csv') or filename_lower.endswith('.txt'):
        return parse_csv_file(contents, sampling_rate)
    else:
        raise ValueError(f"不支持的文件格式: {filename}")

def parse_csv_file(contents, sampling_rate):
    content_str = contents.decode('utf-8')
    lines = content_str.strip().split('\n')
    lines = [line.strip() for line in lines if line.strip() and not line.startswith('#')]
    
    header_line = lines[0]
    headers = [h.strip().lower() for h in header_line.split(',')]
    
    time_col = headers.index('time') if 'time' in headers else headers.index('t') if 't' in headers else 0
    
    possible_incident = ['incident', 'voltage1', 'v1', 'i', 'channel1']
    incident_col = 1
    for name in possible_incident:
        if name in headers:
            incident_col = headers.index(name)
            break
    
    possible_reflected = ['reflected', 'voltage2', 'v2', 'r', 'channel2']
    reflected_col = 2
    for name in possible_reflected:
        if name in headers:
            reflected_col = headers.index(name)
            break
    
    possible_transmitted = ['transmitted', 'voltage3', 'v3', 'channel3']
    transmitted_col = -1
    for name in possible_transmitted:
        if name in headers:
            transmitted_col = headers.index(name)
            break
    
    data = []
    max_col = max(time_col, incident_col, reflected_col) + 1
    
    for line in lines[1:]:
        values = line.split(',')
        if len(values) >= max_col:
            row = [
                float(values[time_col].strip()),
                float(values[incident_col].strip()),
                float(values[reflected_col].strip())
            ]
            if transmitted_col >= 0 and len(values) > transmitted_col:
                row.append(float(values[transmitted_col].strip()))
            else:
                row.append(0.0)
            data.append(row)
    
    data = np.array(data)
    return data[:, 0], data[:, 1], data[:, 2], data[:, 3]

def parse_excel_file(contents, sampling_rate):
    try:
        df = pd.read_excel(io.BytesIO(contents))
    except Exception as e:
        raise ValueError(f"Excel文件解析失败: {str(e)}")
    
    df.columns = [str(col).lower().strip() for col in df.columns]
    
    time_col = 'time' if 'time' in df.columns else 't' if 't' in df.columns else df.columns[0]
    incident_col = 'incident' if 'incident' in df.columns else 'i' if 'i' in df.columns else df.columns[1]
    reflected_col = 'reflected' if 'reflected' in df.columns else 'r' if 'r' in df.columns else df.columns[2]
    transmitted_col = 'transmitted' if 'transmitted' in df.columns else 't' if 't' in df.columns and 't' != time_col else df.columns[3]
    
    time = df[time_col].values.astype(float)
    incident = df[incident_col].values.astype(float)
    reflected = df[reflected_col].values.astype(float)
    transmitted = df[transmitted_col].values.astype(float)
    
    return time, incident, reflected, transmitted

def parse_pdf_file(contents, sampling_rate):
    try:
        pdf_reader = PyPDF2.PdfReader(io.BytesIO(contents))
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text()
        
        lines = text.strip().split('\n')
        data_lines = []
        in_table = False
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 4:
                try:
                    float(parts[0])
                    float(parts[1])
                    float(parts[2])
                    float(parts[3])
                    data_lines.append(parts[:4])
                    in_table = True
                except ValueError:
                    if in_table:
                        break
        
        if not data_lines:
            raise ValueError("PDF中未找到有效的数据表")
        
        data = np.array(data_lines, dtype=float)
        time = data[:, 0]
        incident = data[:, 1]
        reflected = data[:, 2]
        transmitted = data[:, 3]
        
        return time, incident, reflected, transmitted
    except Exception as e:
        raise ValueError(f"PDF文件解析失败: {str(e)}")

@app.post("/api/analyze/hopkinson-file")
async def analyze_hopkinson_file(
    file: UploadFile = File(...),
    aerogel_ratio: float = Form(...),
    concrete_ratio: float = Form(...),
    porosity: float = Form(...),
    sampling_rate: float = Form(1e6),
    auto_detect_transmitted: bool = Form(True)
):
    try:
        contents = await file.read()
        
        time, incident, reflected, transmitted = parse_data_file(contents, file.filename, sampling_rate)
        
        incident = SignalProcessor.lowpass_filter(incident, fs=sampling_rate)
        reflected = SignalProcessor.lowpass_filter(reflected, fs=sampling_rate)
        transmitted = SignalProcessor.lowpass_filter(transmitted, fs=sampling_rate)
        
        incident = SignalProcessor.baseline_correct(incident)
        reflected = SignalProcessor.baseline_correct(reflected)
        transmitted = SignalProcessor.baseline_correct(transmitted)
        
        transmitted_detection = SignalProcessor.detect_transmitted_wave(transmitted)
        
        use_three_wave = transmitted_detection['detected']
        if not auto_detect_transmitted:
            use_three_wave = transmitted_detection['detected']
        
        if use_three_wave:
            stress_strain = SignalProcessor.calculate_stress_strain_three_wave(
                incident.tolist(), reflected.tolist(), transmitted.tolist(), time.tolist()
            )
            analysis_method = 'three_wave_method'
            confidence_degradation = 0
        else:
            stress_strain = SignalProcessor.calculate_stress_strain_missing_transmitted(
                incident.tolist(), reflected.tolist(), time.tolist()
            )
            analysis_method = stress_strain.get('method', 'one_wave_approximation')
            confidence_degradation = stress_strain.get('confidence_degradation', 0.25)
        
        mixture_density = aerogel_ratio * (150 * (1 - porosity) + 10 * porosity) + \
                         concrete_ratio * (2400 * (1 - porosity) + 200 * porosity)
        mixture_modulus = aerogel_ratio * (50 * (1 - porosity) + 1 * porosity) + \
                         concrete_ratio * (30000 * (1 - porosity) + 100 * porosity)
        plateau_stress = 0.8 * mixture_modulus * (porosity ** 1.5)
        densification_strain = 0.6 + 0.3 * porosity
        
        intermediate_result = {
            'density': round(mixture_density, 2),
            'modulus': round(mixture_modulus, 2),
            'plateau_stress': round(plateau_stress, 2),
            'densification_strain': round(densification_strain, 3),
            'energy_absorption': round(stress_strain['energy_absorption'], 3),
            'strain_rate': round(np.max(np.abs(stress_strain['strain_rate'])) if 'strain_rate' in stress_strain else 1000, 0),
            'aerogel_ratio': aerogel_ratio,
            'concrete_ratio': concrete_ratio,
            'porosity': porosity,
            'pressure': None,
            'analysis_method': analysis_method,
            'model_confidence': round(max(0, 0.85 - confidence_degradation), 2),
            'data_source': 'experimental_file',
            'filename': file.filename,
            'data_points': len(time)
        }
        
        ea_evaluation = SignalProcessor.evaluate_energy_absorption_effect(intermediate_result, transmitted_detection)
        
        result = {
            **intermediate_result,
            'waveforms': {
                'incident': incident.tolist(),
                'reflected': reflected.tolist(),
                'transmitted': transmitted.tolist(),
                'time': time.tolist(),
                'sampling_rate': sampling_rate
            },
            'stress_strain': stress_strain,
            'apparatus_config': {
                'incident_bar_length': SHPB_CONFIG.incident_bar_length,
                'transmitted_bar_length': SHPB_CONFIG.transmitted_bar_length,
                'absorption_bar_length': SHPB_CONFIG.absorption_bar_length,
                'bar_diameter': SHPB_CONFIG.bar_diameter,
                'elastic_modulus': SHPB_CONFIG.elastic_modulus,
                'wave_speed': SHPB_CONFIG.wave_speed,
                'impedance': SHPB_CONFIG.impedance
            },
            'transmitted_detection': transmitted_detection,
            'energy_absorption_evaluation': ea_evaluation,
            'experimental_parameters': {
                'pressure': None,
                'strain_rate': intermediate_result['strain_rate'],
                'aerogel_ratio': aerogel_ratio,
                'concrete_ratio': concrete_ratio,
                'porosity': porosity,
                'auto_detection_used': auto_detect_transmitted,
                'detection_snr': transmitted_detection['snr'],
                'detection_threshold': transmitted_detection['snr_threshold'],
                'data_source': 'experimental_file',
                'filename': file.filename
            }
        }
        
        return {"status": "success", "data": result}
    
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"文件解析失败: {str(e)}")

@app.post("/api/optimize/ratio")
async def optimize_ratio(
    target_energy: float = Form(...),
    target_density: float = Form(...),
    target_modulus: float = Form(...),
    api_key: str = Form(...)
):
    target_props = {
        'energy_absorption': target_energy,
        'density': target_density,
        'modulus': target_modulus
    }
    
    algorithm_result = bayesian_optimization(target_props)
    
    messages = [
        {
            "role": "user",
            "content": f"""
            你是一位材料科学专家，专注于有机-无机混合材料（气凝胶+混凝土）的吸能性能研究。
            
            优化目标：
            - 目标能量吸收：{target_energy} J/cm³
            - 目标密度：{target_density} kg/m³
            - 目标模量：{target_modulus} MPa
            
            贝叶斯优化算法推荐的配比方案：
            - 气凝胶比例：{algorithm_result['aerogel_ratio']:.2%}
            - 混凝土比例：{algorithm_result['concrete_ratio']:.2%}
            - 孔隙率：{algorithm_result['porosity']:.1%}
            
            算法预测的性能：
            {json.dumps(algorithm_result['predicted_properties'], indent=2)}
            
            优化置信度：{algorithm_result['confidence']:.1%}
            
            请完成以下任务：
            1. 评估该配比方案的物理/化学可行性
            2. 分析气凝胶与混凝土的协同作用机制
            3. 评估孔隙率对吸能性能的影响权重
            4. 如有不合理之处，提出修正建议
            5. 输出最终推荐的配比及详细解释
            
            请用专业、详细的中文回答。
            """
        }
    ]
    
    try:
        response = Generation.call(
            model=MODEL_TEXT,
            messages=messages,
            api_key=api_key
        )
        llm_analysis = response.output.choices[0].message.content
        
        algorithm_result['llm_analysis'] = llm_analysis
        
        return {"status": "success", "data": algorithm_result}
    except Exception as e:
        algorithm_result['llm_analysis'] = f"LLM分析失败: {str(e)}"
        return {"status": "partial", "data": algorithm_result}

@app.post("/api/analyze/morphology")
async def analyze_morphology(
    aerogel_ratio: float = Form(...),
    concrete_ratio: float = Form(...),
    api_key: str = Form(...),
    file: UploadFile = File(...),
    scale_factor: float = Form(1.0),
    scale_unit: str = Form('μm')
):
    image_ext = os.path.splitext(file.filename)[1]
    image_filename = f"{uuid.uuid4().hex}{image_ext}"
    image_path = os.path.join(UPLOAD_DIR, image_filename)
    
    try:
        contents = await file.read()
        with open(image_path, "wb") as f:
            f.write(contents)
        
        img = Image.open(io.BytesIO(contents))
        width, height = img.size
        if width > 2048 or height > 2048:
            img.thumbnail((2048, 2048))
            img.save(image_path)
        
        composition = {
            'aerogel_ratio': aerogel_ratio,
            'concrete_ratio': concrete_ratio
        }
        
        sem_result = analyze_sem_for_pore_size(image_path, composition, api_key)
        
        try:
            sem_data = json.loads(sem_result)
        except:
            sem_data = {
                'analysis': sem_result,
                'pore_size_mean': None,
                'porosity_estimate': None
            }
        
        text_prompt = f"""
        你是一位材料科学家，专注于有机-无机混合材料（气凝胶+混凝土）的形貌-性能关联性研究。
        
        当前材料配比：
        - 气凝胶（有机相）比例：{aerogel_ratio:.1%}
        - 混凝土（无机相）比例：{concrete_ratio:.1%}
        
        SEM分析提取的形貌参数：
        {json.dumps(sem_data, indent=2)}
        
        请完成以下分析：
        1. 描述孔隙结构特征及其形成机制
        2. 分析气凝胶与混凝土配比如何影响孔隙形貌的形成
        3. 建立形貌参数（孔径、孔隙率）与吸能性能之间的关联模型
        4. 针对形貌缺陷提出配比或工艺改进建议
        5. 评估该形貌对材料缓冲吸能性能的影响权重
        
        请用专业、详细的中文回答。
        """
        
        messages = [
            {
                "role": "user",
                "content": [
                    {"image": f"file://{image_path}"},
                    {"text": text_prompt}
                ]
            }
        ]
        
        response = MultiModalConversation.call(model=MODEL_VL, messages=messages, api_key=api_key)
        analysis = response.output.choices[0].message.content
        
        if sem_data.get('pore_size_mean'):
            sem_data['pore_size_mean'] = round(sem_data['pore_size_mean'] * scale_factor, 2)
        if sem_data.get('pore_size_std'):
            sem_data['pore_size_std'] = round(sem_data['pore_size_std'] * scale_factor, 2)
        if sem_data.get('wall_thickness'):
            sem_data['wall_thickness'] = round(sem_data['wall_thickness'] * scale_factor, 2)
        
        return {
            "status": "success",
            "analysis": analysis,
            "sem_parameters": sem_data,
            "image_url": f"/uploads/{image_filename}",
            "scale_info": {
                "scale_factor": scale_factor,
                "scale_unit": scale_unit,
                "description": f"图像标尺已校准，测量单位为{scale_unit}"
            }
        }
    except Exception as e:
        if os.path.exists(image_path):
            os.remove(image_path)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/collaborative-analysis")
async def collaborative_analysis(
    hopkinson_result: str = Form(None),
    morphology_result: str = Form(None),
    optimization_result: str = Form(None)
):
    hopkinson_data = None
    morphology_data = None
    optimization_data = None
    
    if hopkinson_result:
        try:
            hopkinson_data = json.loads(hopkinson_result)
        except:
            hopkinson_data = None
    
    if morphology_result:
        try:
            morphology_data = json.loads(morphology_result)
        except:
            morphology_data = None
    
    if optimization_result:
        try:
            optimization_data = json.loads(optimization_result)
        except:
            optimization_data = None
    
    modules = []
    
    if hopkinson_data:
        confidence = hopkinson_data.get('model_confidence', 0.7)
        data_source = hopkinson_data.get('data_source', 'simulated')
        completeness = 0.8 if data_source == 'experimental_file' else 0.5
        if hopkinson_data.get('transmitted_detection', {}).get('detected', True):
            completeness += 0.2
        
        modules.append({
            'name': 'hopkinson',
            'label': '霍普金森压杆分析',
            'confidence': confidence,
            'completeness': completeness,
            'weight': 0,
            'data': {
                'energy_absorption': hopkinson_data.get('energy_absorption'),
                'plateau_stress': hopkinson_data.get('plateau_stress'),
                'density': hopkinson_data.get('density'),
                'analysis_method': hopkinson_data.get('analysis_method'),
                'ea_evaluation': hopkinson_data.get('energy_absorption_evaluation')
            }
        })
    
    if morphology_data:
        sem_params = morphology_data.get('sem_parameters', {})
        has_pore_size = sem_params.get('pore_size_mean') is not None
        has_porosity = sem_params.get('porosity_estimate') is not None
        
        confidence = 0.7
        completeness = 0.3
        if has_pore_size:
            completeness += 0.3
        if has_porosity:
            completeness += 0.2
        
        modules.append({
            'name': 'morphology',
            'label': '形貌分析',
            'confidence': confidence,
            'completeness': completeness,
            'weight': 0,
            'data': {
                'pore_size_mean': sem_params.get('pore_size_mean'),
                'porosity_estimate': sem_params.get('porosity_estimate'),
                'wall_thickness': sem_params.get('wall_thickness'),
                'pore_type_ratio': sem_params.get('pore_type_ratio')
            }
        })
    
    if optimization_data:
        confidence = optimization_data.get('confidence', 0.6)
        has_llm_analysis = optimization_data.get('llm_analysis') is not None
        
        completeness = 0.5
        if has_llm_analysis:
            completeness += 0.3
        
        modules.append({
            'name': 'optimization',
            'label': '配比优化',
            'confidence': confidence,
            'completeness': completeness,
            'weight': 0,
            'data': {
                'aerogel_ratio': optimization_data.get('aerogel_ratio'),
                'concrete_ratio': optimization_data.get('concrete_ratio'),
                'porosity': optimization_data.get('porosity'),
                'predicted_ea': optimization_data.get('predicted_properties', {}).get('energy_absorption')
            }
        })
    
    total_weight_sum = sum(m['confidence'] * m['completeness'] for m in modules)
    
    if total_weight_sum > 0:
        for m in modules:
            m['weight'] = round(m['confidence'] * m['completeness'] / total_weight_sum, 3)
    
    weighted_ea = 0
    weighted_confidence = 0
    
    for m in modules:
        if m['name'] == 'hopkinson' and m['data'].get('energy_absorption'):
            weighted_ea += m['data']['energy_absorption'] * m['weight']
        elif m['name'] == 'optimization' and m['data'].get('predicted_ea'):
            weighted_ea += m['data']['predicted_ea'] * m['weight']
        weighted_confidence += m['confidence'] * m['weight']
    
    weighted_ea = round(weighted_ea, 3)
    weighted_confidence = round(weighted_confidence, 3)
    
    if weighted_ea >= 50:
        overall_level = 'excellent'
        overall_assessment = '该材料整体表现优秀，具有优异的吸能性能'
    elif weighted_ea >= 30:
        overall_level = 'good'
        overall_assessment = '该材料整体表现良好，吸能性能满足需求'
    elif weighted_ea >= 15:
        overall_level = 'moderate'
        overall_assessment = '该材料整体表现一般，建议进一步优化'
    else:
        overall_level = 'poor'
        overall_assessment = '该材料吸能性能较差，需要重新设计配比'
    
    recommendations = []
    
    if morphology_data:
        sem_params = morphology_data.get('sem_parameters', {})
        pore_size = sem_params.get('pore_size_mean')
        if pore_size and pore_size > 50:
            recommendations.append('当前孔径偏大，建议减小孔径以提高吸能效率')
        elif pore_size and pore_size < 10:
            recommendations.append('当前孔径偏小，建议增大孔径以增加能量吸收空间')
    
    if optimization_data:
        recommendations.append(f'建议配比：气凝胶{(optimization_data.get("aerogel_ratio", 0)*100):.1f}%，混凝土{(optimization_data.get("concrete_ratio", 0)*100):.1f}%，孔隙率{(optimization_data.get("porosity", 0)*100):.1f}%')
    
    return {
        'status': 'success',
        'modules': modules,
        'weighted_energy_absorption': weighted_ea,
        'overall_confidence': weighted_confidence,
        'overall_level': overall_level,
        'overall_assessment': overall_assessment,
        'recommendations': recommendations,
        'total_modules': len(modules)
    }

@app.post("/api/generate-report")
async def generate_report(
    hopkinson_analysis: str = Form(None),
    optimization_result: str = Form(None),
    morphology_analysis: str = Form(None),
    api_key: str = Form(...)
):
    sections = []
    if hopkinson_analysis:
        sections.append("【霍普金森压杆分析】\n" + hopkinson_analysis)
    if optimization_result:
        sections.append("【配比优化结果】\n" + optimization_result)
    if morphology_analysis:
        sections.append("【形貌分析】\n" + morphology_analysis)
    
    content = "你是一位专业的材料分析报告撰写专家，专注于有机-无机混合材料（气凝胶+混凝土）的吸能性能研究。\n\n"
    content += "根据以下分析数据，生成一份完整的多孔缓冲吸能材料分析报告：\n\n"
    content += "\n\n".join(sections)
    content += "\n\n报告要求：\n"
    content += "1. 结构清晰，包含摘要、引言、实验方法（霍普金森压杆）、分析结果、结论与建议等部分\n"
    content += "2. 使用专业术语，数据准确\n"
    content += "3. 提供详细的图表建议\n"
    content += "4. 明确各参数对吸能性能的影响权重\n"
    content += "5. 输出格式为Markdown\n\n"
    content += "请用中文撰写。"
    
    messages = [{"role": "user", "content": content}]
    
    try:
        response = Generation.call(
            model=MODEL_TEXT,
            messages=messages,
            api_key=api_key
        )
        report = response.output.choices[0].message.content
        
        return {"status": "success", "report": report}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/uploads/{filename}")
async def get_uploaded_file(filename: str):
    file_path = os.path.join(UPLOAD_DIR, filename)
    if os.path.exists(file_path):
        return FileResponse(file_path)
    raise HTTPException(status_code=404, detail="文件未找到")

@app.post("/api/agent/pipeline")
async def agent_pipeline(
    hopkinson_result: str = Form(...),
    api_key: str = Form(...)
):
    try:
        result_data = json.loads(hopkinson_result)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"无效的霍普金森结果数据: {str(e)}")
    
    agent = AgentPipeline(api_key)
    pipeline_result = agent.run_pipeline(result_data)
    
    return {"status": "success", "data": pipeline_result}

@app.post("/api/agent/preprocess")
async def agent_preprocess(
    raw_data: str = Form(...),
    api_key: str = Form(...)
):
    try:
        data = json.loads(raw_data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"无效的数据格式: {str(e)}")
    
    agent = AgentPipeline(api_key)
    result = agent.llm_preprocess_data(data)
    
    return {"status": "success", "data": result}

@app.post("/api/agent/feature-extraction")
async def agent_feature_extraction(
    data: str = Form(...),
    api_key: str = Form(...)
):
    try:
        processed_data = json.loads(data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"无效的数据格式: {str(e)}")
    
    agent = AgentPipeline(api_key)
    result = agent.llm_feature_extraction(processed_data)
    
    return {"status": "success", "data": result}

@app.post("/api/agent/analysis")
async def agent_analysis(
    hopkinson_result: str = Form(...),
    features: str = Form("{}"),
    api_key: str = Form(...)
):
    try:
        result_data = json.loads(hopkinson_result)
        features_data = json.loads(features)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"无效的数据格式: {str(e)}")
    
    agent = AgentPipeline(api_key)
    result = agent.llm_result_analysis(result_data, features_data)
    
    return {"status": "success", "analysis": result}

class TaskScheduler:
    def __init__(self, max_concurrent: int = 3):
        self.queue = asyncio.Queue()
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.tasks = {}
        self.running = False
        self.worker_count = max_concurrent
    
    async def start(self):
        self.running = True
        for i in range(self.worker_count):
            asyncio.create_task(self.worker(f"worker-{i}"))
    
    async def stop(self):
        self.running = False
        for _ in range(self.worker_count):
            await self.queue.put(None)
    
    async def worker(self, name: str):
        while self.running:
            task = await self.queue.get()
            if task is None:
                break
            
            task_id = task["task_id"]
            try:
                async with self.semaphore:
                    result = await asyncio.to_thread(task["func"], **task["args"])
                    self.tasks[task_id]["status"] = "completed"
                    self.tasks[task_id]["result"] = result
                    self.tasks[task_id]["completed_at"] = datetime.now().isoformat()
            except Exception as e:
                self.tasks[task_id]["status"] = "failed"
                self.tasks[task_id]["error"] = str(e)
                self.tasks[task_id]["completed_at"] = datetime.now().isoformat()
            
            self.queue.task_done()
    
    async def submit(self, func, **args) -> str:
        task_id = str(uuid.uuid4())
        self.tasks[task_id] = {
            "task_id": task_id,
            "status": "pending",
            "submitted_at": datetime.now().isoformat(),
            "completed_at": None,
            "result": None,
            "error": None
        }
        
        await self.queue.put({
            "task_id": task_id,
            "func": func,
            "args": args
        })
        
        return task_id
    
    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        return self.tasks.get(task_id)

task_scheduler = TaskScheduler(max_concurrent=3)

@app.on_event("startup")
async def startup():
    await task_scheduler.start()

@app.on_event("shutdown")
async def shutdown():
    await task_scheduler.stop()

def run_batch_hopkinson_analysis(params: Dict[str, Any]) -> Dict[str, Any]:
    aerogel_ratio = params.get('aerogel_ratio', 0.5)
    concrete_ratio = params.get('concrete_ratio', 0.5)
    porosity = params.get('porosity', 0.4)
    strain_rate = params.get('strain_rate', 1000)
    pressure = params.get('pressure', 50)
    
    mixture_density = aerogel_ratio * (150 * (1 - porosity) + 10 * porosity) + \
                     concrete_ratio * (2400 * (1 - porosity) + 200 * porosity)
    mixture_modulus = aerogel_ratio * (50 * (1 - porosity) + 1 * porosity) + \
                     concrete_ratio * (30000 * (1 - porosity) + 100 * porosity)
    plateau_stress = 0.8 * mixture_modulus * (porosity ** 1.5)
    densification_strain = 0.6 + 0.3 * porosity
    strain_rate_effect = 1 + 0.0001 * (strain_rate - 1000)
    energy_absorption = plateau_stress * densification_strain / 1000 * strain_rate_effect
    
    waveforms = SignalProcessor.simulate_waveforms(pressure, aerogel_ratio, concrete_ratio, porosity, strain_rate)
    transmitted_detection = SignalProcessor.detect_transmitted_wave(waveforms['transmitted'])
    use_three_wave = transmitted_detection['detected']
    
    if use_three_wave:
        stress_strain = SignalProcessor.calculate_stress_strain_three_wave(
            waveforms['incident'], waveforms['reflected'], waveforms['transmitted'], waveforms['time']
        )
        analysis_method = 'three_wave_method'
    else:
        stress_strain = SignalProcessor.calculate_stress_strain_missing_transmitted(
            waveforms['incident'], waveforms['reflected'], waveforms['time']
        )
        analysis_method = stress_strain.get('method', 'one_wave_approximation')
    
    return {
        'aerogel_ratio': aerogel_ratio,
        'concrete_ratio': concrete_ratio,
        'porosity': porosity,
        'strain_rate': strain_rate,
        'pressure': pressure,
        'energy_absorption': round(stress_strain['energy_absorption'], 3),
        'density': round(mixture_density, 2),
        'modulus': round(mixture_modulus, 2),
        'plateau_stress': round(plateau_stress * strain_rate_effect, 2),
        'densification_strain': round(densification_strain, 3),
        'analysis_method': analysis_method,
        'transmitted_detected': transmitted_detection['detected'],
        'snr': transmitted_detection['snr']
    }

@app.post("/api/batch/analyze")
async def batch_analyze(
    requests: str = Form(...),
    api_key: str = Form(...)
):
    try:
        batch_requests = json.loads(requests)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"无效的请求格式: {str(e)}")
    
    if not isinstance(batch_requests, list) or len(batch_requests) == 0:
        raise HTTPException(status_code=400, detail="请求列表不能为空")
    
    task_ids = []
    for params in batch_requests:
        if isinstance(params, dict):
            params['api_key'] = api_key
            task_id = await task_scheduler.submit(run_batch_hopkinson_analysis, params=params)
            task_ids.append(task_id)
    
    return {
        "status": "accepted",
        "task_ids": task_ids,
        "total_tasks": len(task_ids),
        "message": "批量任务已提交，请通过任务ID查询进度"
    }

@app.get("/api/task/status")
async def get_task_status(task_id: str = None, all: bool = False):
    if all:
        return {"status": "success", "tasks": task_scheduler.tasks}
    
    if not task_id:
        raise HTTPException(status_code=400, detail="请提供task_id参数")
    
    task = task_scheduler.get_task_status(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    return {"status": "success", "task": task}

@app.post("/api/simulation/config")
async def get_simulation_config():
    return {
        "status": "success",
        "config": {
            "incident_bar": {
                "length": SHPB_CONFIG.incident_bar_length,
                "diameter": SHPB_CONFIG.bar_diameter,
                "material": "steel"
            },
            "transmitted_bar": {
                "length": SHPB_CONFIG.transmitted_bar_length,
                "diameter": SHPB_CONFIG.bar_diameter,
                "material": "steel"
            },
            "absorption_bar": {
                "length": SHPB_CONFIG.absorption_bar_length,
                "diameter": SHPB_CONFIG.bar_diameter,
                "material": "rubber"
            },
            "specimen": {
                "diameter": SHPB_CONFIG.bar_diameter,
                "length": 20,
                "material": "composite"
            },
            "material_properties": {
                "elastic_modulus": SHPB_CONFIG.elastic_modulus,
                "wave_speed": SHPB_CONFIG.wave_speed,
                "impedance": SHPB_CONFIG.impedance
            }
        }
    }

@app.post("/api/simulation/run")
async def run_simulation(
    aerogel_ratio: float = Form(...),
    concrete_ratio: float = Form(...),
    porosity: float = Form(...),
    strain_rate: float = Form(1000),
    pressure: float = Form(50),
    duration: float = Form(200e-6)
):
    fs = 1e6
    num_points = int(duration * fs)
    
    waveforms = SignalProcessor.simulate_waveforms(pressure, aerogel_ratio, concrete_ratio, porosity, strain_rate)
    
    time_data = waveforms['time']
    incident_data = waveforms['incident']
    reflected_data = waveforms['reflected']
    transmitted_data = waveforms['transmitted']
    
    downsample_factor = max(1, len(time_data) // 500)
    simulation_data = []
    
    for i in range(0, len(time_data), downsample_factor):
        simulation_data.append({
            'time': round(time_data[i] * 1e6, 2),
            'incident': round(incident_data[i] * 1e6, 2),
            'reflected': round(reflected_data[i] * 1e6, 2),
            'transmitted': round(transmitted_data[i] * 1e6, 2)
        })
    
    mixture_modulus = aerogel_ratio * (50 * (1 - porosity) + 1 * porosity) + \
                     concrete_ratio * (30000 * (1 - porosity) + 100 * porosity)
    mixture_density = aerogel_ratio * (150 * (1 - porosity) + 10 * porosity) + \
                     concrete_ratio * (2400 * (1 - porosity) + 200 * porosity)
    plateau_stress = 0.8 * mixture_modulus * (porosity ** 1.5)
    
    strain_values = np.linspace(0, 0.8, 100)
    stress_values = []
    damage_values = []
    
    for strain in strain_values:
        if strain < 0.1:
            stress = mixture_modulus * strain
            damage = 0
        elif strain < 0.4:
            stress = plateau_stress
            damage = (strain - 0.1) / 0.3 * 0.3
        else:
            stress = plateau_stress * (1 - (strain - 0.4) / 0.4 * 0.5)
            damage = 0.3 + (strain - 0.4) / 0.4 * 0.7
        
        stress_values.append(round(stress, 2))
        damage_values.append(round(damage, 3))
    
    return {
        "status": "success",
        "simulation": {
            "waveform_sequence": simulation_data,
            "stress_strain_sequence": [
                {"strain": round(s, 3), "stress": stress_values[i], "damage": damage_values[i]}
                for i, s in enumerate(strain_values)
            ],
            "material_state": {
                "modulus": round(mixture_modulus, 2),
                "density": round(mixture_density, 2),
                "plateau_stress": round(plateau_stress, 2),
                "aerogel_ratio": aerogel_ratio,
                "concrete_ratio": concrete_ratio,
                "porosity": porosity
            }
        }
    }

@app.get("/api/model-info")
async def model_info():
    return {
        "model_text": MODEL_TEXT,
        "model_vl": MODEL_VL,
        "training_samples": len(hopkinson_data),
        "model_trained": energy_model is not None,
        "task_scheduler": {
            "max_concurrent": task_scheduler.worker_count,
            "pending_tasks": task_scheduler.queue.qsize(),
            "active_tasks": len([t for t in task_scheduler.tasks.values() if t["status"] == "pending"])
        }
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)