/**
 * バックエンド登録API クライアント
 * エンドポイント: http://localhost:8000 (register_api.py)
 */

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export interface Member {
  id:         string;
  name:       string;
  is_present: boolean;
  last_seen:  string | null;
  photo_url:  string | null;
}

export interface RegisterResult {
  success:   boolean;
  member_id: string;
  name:      string;
  message:   string;
}

// ─── メンバー一覧取得 ───
export async function fetchMembers(): Promise<Member[]> {
  const res = await fetch(`${API_BASE}/members`);
  if (!res.ok) throw new Error(`メンバー取得失敗: ${res.status}`);
  return res.json();
}

// ─── メンバー登録（1枚の顔写真を送信）───
export async function registerMember(
  name:  string,
  blob:  Blob,
): Promise<RegisterResult> {
  const form = new FormData();
  form.append("name",  name);
  form.append("image", blob, "face.jpg");

  const res = await fetch(`${API_BASE}/register`, {
    method: "POST",
    body:   form,
  });

  const data = await res.json();
  if (!res.ok) throw new Error(data.detail ?? `登録失敗: ${res.status}`);
  return data;
}

// ─── メンバー削除 ───
export async function deleteMember(id: string): Promise<void> {
  const res = await fetch(`${API_BASE}/members/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`削除失敗: ${res.status}`);
}

// ─── Daemon 制御 ───
export interface DaemonStatus { running: boolean; pid: number | null; }

export async function getDaemonStatus(): Promise<DaemonStatus> {
  const res = await fetch(`${API_BASE}/daemon/status`);
  if (!res.ok) throw new Error("ステータス取得失敗");
  return res.json();
}

export async function startDaemon(): Promise<void> {
  const res = await fetch(`${API_BASE}/daemon/start`, { method: "POST" });
  if (!res.ok) throw new Error("起動失敗");
}

export async function stopDaemon(): Promise<void> {
  const res = await fetch(`${API_BASE}/daemon/stop`, { method: "POST" });
  if (!res.ok) throw new Error("停止失敗");
}
