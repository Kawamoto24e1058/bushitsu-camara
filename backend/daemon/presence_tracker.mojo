"""
在室トラッカー（遅延判定ロジック）
──────────────────────────────────────────────────
ルール：
  入室判定 … PRESENCE_THRESHOLD_SEC 秒間連続検知で「入室」とみなす
  退室判定 … ABSENCE_THRESHOLD_SEC  秒間未検知で「退室」とみなす

これにより、廊下を通り過ぎた・立ち話をしただけの人物を誤通知しない。
"""

from python import Python
from time import now


struct TrackedPerson:
    """1人分の追跡状態"""
    var member_id:    String
    var first_seen:   Float64   # Unix タイムスタンプ（秒）
    var last_seen:    Float64
    var notified:     Bool      # 入室通知済みフラグ

    fn __init__(inout self, member_id: String, ts: Float64):
        self.member_id  = member_id
        self.first_seen = ts
        self.last_seen  = ts
        self.notified   = False

    fn duration_sec(self, now_ts: Float64) -> Float64:
        """最初の検知からの経過秒数"""
        return now_ts - self.first_seen

    fn absence_sec(self, now_ts: Float64) -> Float64:
        """最後の検知からの経過秒数（不在時間）"""
        return now_ts - self.last_seen


# ───────────────────────────────────────────────
# Python 側実装への橋渡し
# Mojo の struct は Python の dict に変換して管理する
# ───────────────────────────────────────────────
fn new_tracker(
    presence_threshold: Float64,
    absence_threshold:  Float64
) raises -> PythonObject:
    """Python 側 PresenceTracker クラスのインスタンスを生成して返す"""
    var pt = Python.import_module("presence_tracker_impl")
    return pt.PresenceTracker(presence_threshold, absence_threshold)
