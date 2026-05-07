"""
GPU 動作確認スクリプト
daemon.py を実行する前にこれを実行して GPU が認識されているか確認する。

実行方法:
  python gpu_check.py
"""

import sys


def check_nvidia_smi():
    print("─── nvidia-smi チェック ───")
    import subprocess, shutil
    if not shutil.which("nvidia-smi"):
        print("  ✗ nvidia-smi が見つかりません → NVIDIA ドライバをインストールしてください")
        return False
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,cuda_version",
         "--format=csv,noheader"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print("  ✗ nvidia-smi の実行に失敗しました")
        return False
    for line in result.stdout.strip().split("\n"):
        parts = [p.strip() for p in line.split(",")]
        print(f"  GPU モデル     : {parts[0]}")
        print(f"  ドライバ       : {parts[1]}")
        print(f"  VRAM           : {parts[2]}")
        if len(parts) > 3:
            print(f"  CUDA バージョン: {parts[3]}")
    return True


def check_tensorflow():
    print("\n─── TensorFlow GPU チェック ───")
    try:
        import tensorflow as tf
        print(f"  TF バージョン  : {tf.__version__}")

        gpus = tf.config.list_physical_devices("GPU")
        if not gpus:
            print("  ✗ TensorFlow が GPU を認識していません")
            print("    → CUDA 11.2 と cuDNN 8.1 がインストールされているか確認してください")
            return False

        for gpu in gpus:
            print(f"  GPU 認識       : ✓ {gpu.name}")
            tf.config.experimental.set_memory_growth(gpu, True)

        print("  メモリ成長モード: 有効（OOM防止）")

        # 簡単な GPU 演算テスト
        import tensorflow as tf
        with tf.device("/GPU:0"):
            a = tf.constant([[1.0, 2.0], [3.0, 4.0]])
            b = tf.matmul(a, a)
        print(f"  GPU 演算テスト : ✓ 成功")
        return True

    except ImportError:
        print("  ✗ TensorFlow がインストールされていません")
        print("    → pip install tensorflow==2.10.0")
        return False
    except Exception as e:
        print(f"  ✗ エラー: {e}")
        return False


def check_deepface():
    print("\n─── DeepFace チェック ───")
    try:
        import tensorflow as tf
        gpus = tf.config.list_physical_devices("GPU")
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)

        import numpy as np
        from deepface import DeepFace

        # 64x64 のランダム画像で推論テスト（顔なしでも動作確認できる）
        dummy = np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8)
        DeepFace.represent(
            img_path=dummy,
            model_name="Facenet512",
            detector_backend="skip",
            enforce_detection=False,
        )
        print("  DeepFace 推論  : ✓ 成功")
        print(f"  推論デバイス   : {'GPU' if gpus else 'CPU'}")
        return True
    except Exception as e:
        print(f"  ✗ エラー: {e}")
        return False


if __name__ == "__main__":
    nv_ok = check_nvidia_smi()
    tf_ok = check_tensorflow()
    df_ok = check_deepface()

    print("\n" + "═" * 40)
    if tf_ok and df_ok:
        print("  ✅  GPU で DeepFace を実行できます")
        print("     daemon.py を起動してください")
    elif nv_ok:
        print("  ⚠️  NVIDIA GPU は検出されましたが TF から認識されていません")
        print("     CUDA 11.2 / cuDNN 8.1 のインストールを確認してください")
    else:
        print("  ⚠️  GPU は利用できません（CPU モードで動作します）")
    print("═" * 40)
    sys.exit(0 if (tf_ok and df_ok) else 1)
