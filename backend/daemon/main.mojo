"""
部室監視デーモン - メインエントリーポイント
Mojo製バックグラウンド監視プロセス。
カメラ映像を解析し、入退室を自動判定してDiscordへ通知する。
"""

from python import Python
from time import sleep
from sys import argv

# Pythonモジュールのインポート
fn setup_python_env() raises -> PythonObject:
    """Python依存パッケージのセットアップ"""
    var sys = Python.import_module("sys")
    _ = sys.path.insert(0, "/app/backend/python_bridge")
    var bridge = Python.import_module("camera_bridge")
    return bridge


fn main() raises:
    print("=== 部室監視デーモン 起動中 ===")

    # Python ブリッジ経由でカメラ・Firebase・Discord を初期化
    var bridge = setup_python_env()
    var config = Python.import_module("config")

    # 設定読み込み
    var presence_threshold_sec = config.PRESENCE_THRESHOLD_SEC    # 30秒
    var absence_threshold_sec  = config.ABSENCE_THRESHOLD_SEC     # 600秒(10分)
    var confidence_threshold   = config.CONFIDENCE_THRESHOLD      # 0.80

    print("設定読み込み完了")
    print("  在室判定閾値 :", presence_threshold_sec, "秒")
    print("  退室判定閾値 :", absence_threshold_sec,  "秒")
    print("  信頼度閾値   :", confidence_threshold)

    # 各サブシステムを起動
    var face_engine      = Python.import_module("face_engine")
    var presence_tracker = Python.import_module("presence_tracker")
    var firebase_client  = Python.import_module("firebase_client")
    var discord_notifier = Python.import_module("discord_notifier")

    # Firestore からメンバー情報をロード
    print("Firestore からメンバー情報を取得中...")
    var members = firebase_client.load_members()
    print("メンバー数:", Python.len(members))

    # カメラキャプチャの開始
    var cap = bridge.open_camera(config.CAMERA_INDEX)
    print("カメラ起動完了 (index=", config.CAMERA_INDEX, ")")
    print("監視開始 — バックグラウンドで静かに動作します")

    # トラッカー初期化
    var tracker = presence_tracker.PresenceTracker(
        presence_threshold_sec,
        absence_threshold_sec
    )

    # メインループ
    var frame_count: Int = 0
    var members_reload_interval: Int = 300   # 5分ごとにFirestoreを再読み込み

    while True:
        frame_count += 1

        # 5分ごとにメンバーリストを更新
        if frame_count % (members_reload_interval * 30) == 0:
            members = firebase_client.load_members()

        # フレーム取得
        var frame = bridge.read_frame(cap)
        if frame is None:
            print("フレーム取得失敗 — スキップ")
            sleep(UInt64(1))
            continue

        # ─── 顔検出（描画なし・推論のみ） ───
        var face_locations = face_engine.detect_faces(frame)

        if Python.len(face_locations) == 0:
            # フレームに人物なし → 退室チェック
            var departed = tracker.check_departures()
            for member_id in departed:
                var member = firebase_client.get_member(member_id)
                firebase_client.update_status(member_id, False)
                discord_notifier.notify_departure(member.name)
                print("[退室]", member.name)
        else:
            # ─── 遅延判定ロジック ───
            # フレームに人物あり → トラッカー更新
            var face_embeddings = face_engine.extract_embeddings(frame, face_locations)

            for i in range(Python.len(face_embeddings)):
                var embedding = face_embeddings[i]

                # すでに通知済みの在室者はスキップ
                var best_match = firebase_client.find_best_match(embedding, members, confidence_threshold)

                if best_match is None:
                    # 未登録メンバー：在室候補としてバッファリング
                    tracker.buffer_unknown(embedding)
                    continue

                var member_id   = best_match["id"]
                var member_name = best_match["name"]
                var confidence  = best_match["confidence"]

                # PresenceTracker に検知を通知
                var should_notify = tracker.update(member_id)

                if should_notify:
                    # 入室通知（まだ在室でない場合のみ）
                    var current_status = firebase_client.get_status(member_id)
                    if not current_status:
                        firebase_client.update_status(member_id, True)
                        discord_notifier.notify_entry(member_name, confidence)
                        print("[入室] ", member_name, " (信頼度:", confidence, ")")

        # CPU 負荷軽減のため約 0.1 秒待機（約 10fps 相当）
        sleep(UInt64(0))   # Mojo では Python の time.sleep を使うほうが安全
        var time_mod = Python.import_module("time")
        _ = time_mod.sleep(0.1)
