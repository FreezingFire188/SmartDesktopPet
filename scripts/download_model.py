import os
import sys
import zipfile
import requests
import time
from tqdm import tqdm

# 配置
MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip"
MODEL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "models")
MODEL_NAME = "vosk-model-small-cn-0.22"
MODEL_PATH = os.path.join(MODEL_DIR, MODEL_NAME)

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
    if not os.path.exists(MODEL_DIR):
        os.makedirs(MODEL_DIR)

    # 检查是否已成功解压
    if os.path.exists(MODEL_PATH) and os.path.isdir(MODEL_PATH):
        # 简单验证一下里面有没有文件
        if len(os.listdir(MODEL_PATH)) > 0:
            print(f"模型目录已存在且有效: {MODEL_PATH}")
            return
        else:
            print("模型目录存在但为空，准备重新下载...")

    # 清理旧的 zip
    clean_zip_files()
    
    zip_path = os.path.join(MODEL_DIR, f"{MODEL_NAME}.zip")
    
    # 下载
    if not download_file_with_retry(MODEL_URL, zip_path):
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
        
        print(f"模型准备就绪: {MODEL_PATH}")
        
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
