"""
在室トラッカー実装（Python）
Mojo から呼び出される遅延判定ロジックの本体。
"""

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class _PersonState:
    member_id: str
    first_seen: float = field(default_factory=time.time)
    last_seen: float  = field(default_factory=time.time)
    notified: bool    = False  # 入室通知済みフラグ


class PresenceTracker:
    """
    在室・退室の遅延判定を管理するトラッカー。

    Parameters
    ----------
    presence_threshold : float
        この秒数継続して検知されたとき「入室」とみなす（デフォルト30秒）
    absence_threshold : float
        この秒数検知されなかったとき「退室」とみなす（デフォルト600秒=10分）
    """

    def __init__(
        self,
        presence_threshold: float = 30.0,
        absence_threshold: float  = 600.0,
    ):
        self._presence_threshold = presence_threshold
        self._absence_threshold  = absence_threshold
        self._tracked: Dict[str, _PersonState] = {}
        self._unknown_buffer: List[dict] = []   # 未登録人物バッファ

    # ──────────────────────────────────────────
    # 入室判定
    # ──────────────────────────────────────────
    def update(self, member_id: str) -> bool:
        """
        member_id の検知を記録する。
        PRESENCE_THRESHOLD を超えて継続検知 かつ まだ通知していない場合に True を返す。
        """
        now = time.time()

        if member_id not in self._tracked:
            self._tracked[member_id] = _PersonState(member_id=member_id)
            return False

        state = self._tracked[member_id]
        state.last_seen = now

        # すでに通知済み（在室中）→ スキップ
        if state.notified:
            return False

        # 継続検知時間が閾値を超えた → 入室確定
        if (now - state.first_seen) >= self._presence_threshold:
            state.notified = True
            return True

        return False

    # ──────────────────────────────────────────
    # 退室判定
    # ──────────────────────────────────────────
    def check_departures(self) -> List[str]:
        """
        最終検知から ABSENCE_THRESHOLD 秒以上経過したメンバーの ID リストを返す。
        そのメンバーはトラッカーから削除される。
        """
        now = time.time()
        departed = []

        for member_id, state in list(self._tracked.items()):
            if state.notified and (now - state.last_seen) >= self._absence_threshold:
                departed.append(member_id)
                del self._tracked[member_id]

        return departed

    # ──────────────────────────────────────────
    # 未登録メンバー
    # ──────────────────────────────────────────
    def buffer_unknown(self, embedding: list) -> None:
        """未登録人物の特徴量をバッファリングする（将来の自動登録提案に使用）"""
        self._unknown_buffer.append({
            "embedding": embedding,
            "timestamp": time.time(),
        })
        # バッファは最大 100 件まで保持
        if len(self._unknown_buffer) > 100:
            self._unknown_buffer.pop(0)

    def reset_member(self, member_id: str) -> None:
        """指定メンバーの追跡状態をリセットする（テスト・デバッグ用）"""
        self._tracked.pop(member_id, None)

    def get_present_members(self) -> List[str]:
        """現在在室中（通知済み）のメンバーID一覧を返す"""
        return [mid for mid, s in self._tracked.items() if s.notified]
