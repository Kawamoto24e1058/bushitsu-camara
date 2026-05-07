"""
Firebase Firestore クライアント（Mojo ラッパー）
Python の firebase-admin SDK を呼び出す薄いラッパー。
"""

from python import Python


fn get_firestore() raises -> PythonObject:
    """Firestore クライアントのシングルトンを返す"""
    var fb = Python.import_module("firebase_client_impl")
    return fb.get_client()


fn load_members() raises -> PythonObject:
    """
    members コレクションを全件取得して Python dict のリストで返す。
    [{id, name, embedding, status, last_seen}, ...]
    """
    var fb = Python.import_module("firebase_client_impl")
    return fb.load_members()


fn get_member(member_id: String) raises -> PythonObject:
    """指定 ID のメンバー情報を返す"""
    var fb = Python.import_module("firebase_client_impl")
    return fb.get_member(member_id)


fn get_status(member_id: String) raises -> Bool:
    """現在の在室ステータスを返す（True=在室, False=退室）"""
    var fb     = Python.import_module("firebase_client_impl")
    var result = fb.get_status(member_id)
    return bool(result)


fn update_status(member_id: String, is_present: Bool) raises:
    """在室ステータスと last_seen タイムスタンプを更新する"""
    var fb = Python.import_module("firebase_client_impl")
    _ = fb.update_status(member_id, is_present)


fn save_member(
    name:      String,
    embedding: PythonObject   # list[float]
) raises -> String:
    """
    新規メンバーを登録して生成された Firestore ドキュメント ID を返す。
    登録APIから呼び出される。
    """
    var fb = Python.import_module("firebase_client_impl")
    var doc_id = fb.save_member(name, embedding)
    return str(doc_id)


fn find_best_match(
    embedding:   PythonObject,   # list[float]
    members:     PythonObject,   # list of member dicts
    threshold:   Float64
) raises -> PythonObject:
    """
    特徴量ベクトルと最も近いメンバーを探す。
    閾値以上の信頼度なら {"id", "name", "confidence"} を返す。
    一致なしなら None を返す。
    """
    var fb = Python.import_module("firebase_client_impl")
    return fb.find_best_match(embedding, members, threshold)
