import os
import sys
import zipfile
import requests
import time
from tqdm import tqdm

# 配置
MODELS = {
    "small": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip",
        "name": "vosk-model-small-cn-0.22",
        "desc": "轻量版 (40MB, 速度快，精度一般)"
    },
    "large": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-cn-0.22.zip",
        "name": "vosk-model-cn-0.22",
        "desc": "完整版 (1.3GB, 精度高，资源占用大)"
    }
}

MODEL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "models")

def clean_zip_files():
    """清理目录下所有的 zip 文件"""
    if not os.path.exists(MODEL_DIR):
        return
    for file in os.listdir(MODEL_DIR):
        if file.endswith(".zip"):
            try:
                os.remove(os.path.join(MODEL_DIR, file))
                print(f"已清理旧文件: {file}")
            except Exception as e:
                print(f"清理文件失败 {file}: {e}")

def download_file_with_retry(url, filename, max_retries=3):
    for i in range(max_retries):
        try:
            print(f"开始下载 (尝试 {i+1}/{max_retries}): {url}")
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            response = requests.get(url, stream=True, timeout=30, headers=headers)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            block_size = 8192
            
            with open(filename, 'wb') as file, tqdm(
                desc=filename,
                total=total_size,
                unit='iB',
                unit_scale=True,
                unit_divisor=1024,
            ) as bar:
                for data in response.iter_content(block_size):
                    size = file.write(data)
                    bar.update(size)
            
            # 简单的文件大小检查 (Vosk 小模型通常 > 30MB)
            if os.path.getsize(filename) < 1024 * 1024:
                raise Exception("下载文件过小，可能已损坏")
                
            return True
            
        except Exception as e:
            print(f"下载失败: {e}")
            if os.path.exists(filename):
                try:
                    os.remove(filename)
                except:
                    pass
            
            if i < max_retries - 1:
                print("等待 3 秒后重试...")
                time.sleep(3)
            else:
                print("达到最大重试次数，放弃。")
                return False

def main():
    print("=== Vosk 中文语音模型下载工具 ===")
    print("请选择要下载的模型版本:")
    print("1. [推荐] 轻量版 (Small) - 适合大多数低配置电脑，下载快")
    print("2. [高级] 完整版 (Large) - 识别更精准，但需下载 1.3GB 数据")
    
    choice = input("请输入选项 (1/2) [默认为1]: ").strip()
    
    if choice == "2":
        model_key = "large"
    else:
        model_key = "small"
        
    model_info = MODELS[model_key]
    model_name = model_info["name"]
    model_url = model_info["url"]
    model_path = os.path.join(MODEL_DIR, model_name)

    if not os.path.exists(MODEL_DIR):
        os.makedirs(MODEL_DIR)

    # 检查是否已成功解压
    if os.path.exists(model_path) and os.path.isdir(model_path):
        # 简单验证一下里面有没有文件
        if len(os.listdir(model_path)) > 0:
            print(f"模型目录已存在且有效: {model_path}")
            
            # 询问是否重新下载
            re_download = input("是否删除现有模型并重新下载? (y/n) [n]: ").strip().lower()
            if re_download != 'y':
                return
            
            # 删除旧目录 (简单实现，建议手动删除，防止权限问题)
            import shutil
            try:
                shutil.rmtree(model_path)
                print("已删除旧模型")
            except Exception as e:
                print(f"删除失败: {e}")
                return

    # 清理旧的 zip
    clean_zip_files()
    
    zip_path = os.path.join(MODEL_DIR, f"{model_name}.zip")
    
    print(f"\n正在下载: {model_info['desc']}")
    # 下载
    if not download_file_with_retry(model_url, zip_path):
        print("错误: 无法下载模型文件。请检查网络连接。")
        return

    print("正在解压模型...")
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(MODEL_DIR)
        print("解压完成")
        
        # 删除 zip
        try:
            os.remove(zip_path)
        except:
            pass
        
        print(f"模型准备就绪: {model_path}")
        
    except zipfile.BadZipFile:
        print("解压失败: 文件校验未通过 (Bad Zip)。")
        try:
            os.remove(zip_path)
        except:
            pass
    except Exception as e:
        print(f"解压过程出错: {e}")

if __name__ == "__main__":
    main()
