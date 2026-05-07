"""
Discord 通知モジュール
Webhook または Bot API 経由でテキスト通知を送信する。
"""

from python import Python


fn _post_webhook(payload: PythonObject) raises:
    """Discord Webhook に JSON をPOSTする"""
    var dn = Python.import_module("discord_notifier_impl")
    _ = dn.post_webhook(payload)


fn notify_entry(name: String, confidence: Float64) raises:
    """
    入室通知を送信する。
    例）「🟢 田中 太郎 が入室しました（信頼度: 94.2%）」
    """
    var dn = Python.import_module("discord_notifier_impl")
    _ = dn.notify_entry(name, confidence)


fn notify_departure(name: String) raises:
    """
    退室通知を送信する。
    例）「🔴 田中 太郎 が退室しました」
    """
    var dn = Python.import_module("discord_notifier_impl")
    _ = dn.notify_departure(name)


fn notify_unknown_face(confidence: Float64) raises:
    """
    未登録の人物が長時間滞在している場合の警告通知。
    """
    var dn = Python.import_module("discord_notifier_impl")
    _ = dn.notify_unknown_face(confidence)
