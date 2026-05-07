<script lang="ts">
  import { onMount } from "svelte";

  const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

  type UnknownFace = {
    id: string;
    timestamp: string;
    image_url: string;
    stem: string;
  };

  let faces: UnknownFace[] = [];
  let loading = true;
  let names: Record<string, string> = {};   // stem → 入力中の名前
  let busy:  Record<string, boolean> = {};  // stem → 処理中フラグ
  let msgs:  Record<string, string> = {};   // stem → エラー/成功メッセージ

  async function fetchFaces() {
    try {
      const res = await fetch(`${API_BASE}/unknown-faces`);
      faces = await res.json();
      // 名前入力フィールドを初期化
      faces.forEach(f => { if (!names[f.stem]) names[f.stem] = ""; });
    } catch (e) {
      console.error(e);
    } finally {
      loading = false;
    }
  }

  async function register(face: UnknownFace) {
    const name = names[face.stem]?.trim();
    if (!name) { msgs[face.stem] = "名前を入力してください"; return; }

    busy[face.stem] = true;
    msgs[face.stem] = "";
    const form = new FormData();
    form.append("name", name);
    try {
      const res  = await fetch(`${API_BASE}/unknown-faces/${face.stem}/register`, {
        method: "POST", body: form,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? "登録失敗");
      msgs[face.stem] = `✅ 「${data.name}」として登録しました`;
      faces = faces.filter(f => f.stem !== face.stem);
    } catch (e: unknown) {
      msgs[face.stem] = `❌ ${e instanceof Error ? e.message : String(e)}`;
    } finally {
      busy[face.stem] = false;
    }
  }

  async function remove(face: UnknownFace) {
    if (!confirm("この写真を削除しますか？")) return;
    await fetch(`${API_BASE}/unknown-faces/${face.stem}`, { method: "DELETE" });
    faces = faces.filter(f => f.stem !== face.stem);
  }

  function fmt(ts: string) {
    try { return new Date(ts).toLocaleString("ja-JP"); } catch { return ts; }
  }

  onMount(fetchFaces);
</script>

<svelte:head><title>未登録者 — 部室監視システム</title></svelte:head>

<div class="max-w-3xl mx-auto">
  <div class="mb-8 flex items-end justify-between">
    <div>
      <h1 class="text-3xl font-bold text-white">未登録者</h1>
      <p class="text-gray-500 text-sm mt-1">入室時に照合できなかった人物の写真。名前をつけて登録できます。</p>
    </div>
    <button on:click={fetchFaces}
            class="text-sm text-gray-400 hover:text-white border border-gray-700
                   hover:border-gray-500 px-4 py-2 rounded-lg transition-colors">
      🔄 更新
    </button>
  </div>

  {#if loading}
    <div class="flex justify-center py-20">
      <div class="w-8 h-8 border-4 border-sky-500 border-t-transparent rounded-full animate-spin"></div>
    </div>

  {:else if faces.length === 0}
    <div class="text-center py-24 text-gray-600">
      <div class="text-6xl mb-4">👤</div>
      <p class="text-lg">未登録者の写真はありません</p>
      <p class="text-sm mt-2">不明な人物が入室したとき、ここに写真が保存されます</p>
    </div>

  {:else}
    <div class="grid gap-4 sm:grid-cols-2">
      {#each faces as face (face.stem)}
        <div class="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
          <!-- 顔写真 -->
          <div class="relative bg-gray-950 aspect-video flex items-center justify-center">
            <img src="{API_BASE}{face.image_url}" alt="unknown"
                 class="max-h-48 object-contain" />
            <div class="absolute top-2 right-2 text-xs text-gray-500 bg-black/60 px-2 py-0.5 rounded">
              {fmt(face.timestamp)}
            </div>
          </div>

          <!-- 登録フォーム -->
          <div class="p-4 space-y-3">
            {#if msgs[face.stem]}
              <div class="text-xs {msgs[face.stem].startsWith('✅') ? 'text-emerald-400' : 'text-red-400'}">
                {msgs[face.stem]}
              </div>
            {/if}

            <input type="text" bind:value={names[face.stem]}
                   placeholder="名前を入力（例: 田中 太郎）"
                   class="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2
                          text-white text-sm placeholder-gray-600 focus:outline-none
                          focus:border-sky-500 focus:ring-1 focus:ring-sky-500 transition-colors" />

            <div class="flex gap-2">
              <button on:click={() => register(face)}
                      disabled={busy[face.stem] || !names[face.stem]?.trim()}
                      class="flex-1 py-2 rounded-lg text-sm font-semibold transition-all
                             bg-emerald-600 hover:bg-emerald-500 text-white
                             disabled:opacity-40 disabled:cursor-not-allowed">
                {busy[face.stem] ? '登録中...' : '✓ この人を登録'}
              </button>
              <button on:click={() => remove(face)}
                      class="px-3 py-2 rounded-lg text-sm text-gray-500 hover:text-red-400
                             border border-gray-700 hover:border-red-800 transition-colors">
                🗑
              </button>
            </div>
          </div>
        </div>
      {/each}
    </div>
  {/if}
</div>
