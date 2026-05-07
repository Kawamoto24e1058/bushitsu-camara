"""
顔検出・特徴量抽出エンジン
OpenCV + face_recognition を Python ブリッジ経由で呼び出す。
描画処理は一切行わず、純粋な数値データのみを返す。
"""

from python import Python


struct FaceEngineConfig:
    """顔認識エンジンの設定値"""
    var model: String            # "hog" (CPU高速) or "cnn" (GPU高精度)
    var upsample_times: Int      # アップサンプリング回数（小さい顔の検出精度向上）
    var num_jitters: Int         # 特徴量生成時のジッター回数（精度↑ vs 速度↓）

    fn __init__(inout self):
        self.model = "hog"
        self.upsample_times = 1
        self.num_jitters = 1


fn detect_faces(frame: PythonObject) raises -> PythonObject:
    """
    フレームから顔の位置座標リストを返す。
    戻り値: [(top, right, bottom, left), ...] の Python リスト
    画面には何も描画しない。
    """
    var fr = Python.import_module("face_recognition")
    var np = Python.import_module("numpy")

    # BGR (OpenCV) → RGB (face_recognition) 変換
    var rgb_frame = frame[:, :, ::-1]

    var locations = fr.face_locations(rgb_frame, model="hog", number_of_times_to_upsample=1)
    return locations


fn extract_embeddings(
    frame: PythonObject,
    face_locations: PythonObject
) raises -> PythonObject:
    """
    検出された顔位置から 128 次元特徴量ベクトルのリストを返す。
    戻り値: [[float, ...], ...] の Python リスト
    """
    var fr = Python.import_module("face_recognition")
    var rgb_frame = frame[:, :, ::-1]

    var encodings = fr.face_encodings(
        rgb_frame,
        known_face_locations=face_locations,
        num_jitters=1,
        model="small"     # "large" は高精度だが低速
    )
    return encodings


fn compare_embeddings(
    unknown: PythonObject,
    known: PythonObject,
    tolerance: Float64
) raises -> PythonObject:
    """
    未知の特徴量ベクトルと登録済みベクトルを比較する。
    戻り値: {"match": bool, "distance": float, "confidence": float}
    """
    var fr  = Python.import_module("face_recognition")
    var np  = Python.import_module("numpy")
    var builtins = Python.import_module("builtins")

    # L2距離を計算
    var distances = fr.face_distance(known, unknown)
    var min_dist  = np.min(distances)
    var min_idx   = np.argmin(distances)

    # 距離 → 信頼度（0.0〜1.0）に変換
    # distance 0.0 = 完全一致, ~0.6 = 境界付近
    var confidence = builtins.max(0.0, 1.0 - float(min_dist) / 0.6)

    var result = Python.dict()
    result["match"]      = float(min_dist) <= tolerance
    result["distance"]   = float(min_dist)
    result["confidence"] = float(confidence)
    result["index"]      = int(min_idx)
    return result


fn extract_single_embedding(image_bytes: PythonObject) raises -> PythonObject:
    """
    登録API用：画像バイトから単一の特徴量ベクトルを抽出して返す。
    顔が見つからない場合は None を返す。
    """
    var fr = Python.import_module("face_recognition")
    var np = Python.import_module("numpy")
    var io = Python.import_module("io")
    var pil_image = Python.import_module("PIL.Image")

    # バイト列 → PIL Image → numpy array
    var img   = pil_image.open(io.BytesIO(image_bytes))
    var frame = np.array(img.convert("RGB"))

    var locations = fr.face_locations(frame, model="hog")
    if Python.len(locations) == 0:
        return Python.none()

    var encodings = fr.face_encodings(frame, known_face_locations=locations, num_jitters=3)
    if Python.len(encodings) == 0:
        return Python.none()

    # 最初に検出された顔の特徴量を Python list で返す
    var builtins = Python.import_module("builtins")
    return builtins.list(encodings[0])
