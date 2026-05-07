<script lang="ts">
  import { onMount, onDestroy } from "svelte";

  const streamUrl = "/stream";
  const API_BASE  = import.meta.env.VITE_API_BASE_URL ?? "";

  type Member = { id: string; name: string; is_present: boolean };
  let present: Member[] = [];
  let pollInterval: ReturnType<typeof setInterval>;

  async function fetchPresence() {
    try {
      const res  = await fetch(`${API_BASE}/members`);
      const data: Member[] = await res.json();
      present = data.filter(m => m.is_present);
    } catch { /* 無視 */ }
  }

  // マウス停止でオーバーレイを隠す
  let showNav = true;
  let navTimer: ReturnType<typeof setTimeout>;
  function resetNav() {
    showNav = true;
    clearTimeout(navTimer);
    navTimer = setTimeout(() => { showNav = false; }, 3000);
  }

  onMount(() => {
    fetchPresence();
    pollInterval = setInterval(fetchPresence, 5000);
    resetNav();
  });
  onDestroy(() => {
    clearInterval(pollInterval);
    clearTimeout(navTimer);
  });
</script>

<svelte:head><title>カメラ映像 — 部室監視システム</title></svelte:head>
<svelte:window on:mousemove={resetNav} on:keydown={resetNav} />

<style>
  .wrap {
    position: fixed; inset: 0;
    background: #000;
    display: flex; align-items: center; justify-content: center;
  }

  .stream { width: 100%; height: 100%; object-fit: contain; display: block; }

  /* 上部ナビ */
  .top-bar {
    position: fixed; top: 0; left: 0; right: 0;
    padding: 10px 18px;
    display: flex; align-items: center; justify-content: space-between;
    background: linear-gradient(to bottom, rgba(0,0,0,0.75) 0%, transparent 100%);
    transition: opacity 0.35s;
  }
  .top-bar.hidden { opacity: 0; pointer-events: none; }

  .live-badge {
    display: flex; align-items: center; gap: 7px;
    font-size: 13px; font-weight: 700; color: #f9fafb;
    letter-spacing: 0.05em;
  }
  .dot {
    width: 9px; height: 9px; border-radius: 50%;
    background: #f87171; box-shadow: 0 0 6px #f87171;
    animation: blink 1.2s ease-in-out infinite;
  }
  @keyframes blink { 0%,100%{opacity:1} 50%{opacity:.3} }

  .btn {
    font-size: 12px; color: #9ca3af;
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.14);
    padding: 5px 13px; border-radius: 8px;
    cursor: pointer; text-decoration: none;
    transition: background .2s, color .2s;
  }
  .btn:hover { background: rgba(255,255,255,0.18); color: #fff; }

  /* 下部 在室情報パネル */
  .bottom-panel {
    position: fixed; bottom: 0; left: 0; right: 0;
    padding: 16px 24px;
    background: linear-gradient(to top, rgba(0,0,0,0.85) 0%, transparent 100%);
    display: flex; align-items: flex-end; gap: 20px;
    transition: opacity 0.35s;
  }
  .bottom-panel.hidden { opacity: 0; }

  .count-block { line-height: 1; }
  .count-num  { font-size: 2.8rem; font-weight: 800; color: #fff; }
  .count-label{ font-size: 0.72rem; color: #9ca3af; margin-top: 2px; }

  .divider { width: 1px; height: 52px; background: rgba(255,255,255,0.15); }

  .names-block { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .name-chip {
    background: rgba(255,255,255,0.1);
    border: 1px solid rgba(255,255,255,0.18);
    color: #f3f4f6;
    font-size: 13px; font-weight: 600;
    padding: 5px 13px; border-radius: 999px;
    backdrop-filter: blur(4px);
  }
  .empty-msg { font-size: 13px; color: #6b7280; }
</style>

<div class="wrap">
  <img class="stream" src={streamUrl} alt="live" />

  <!-- 上部ナビ（マウス動作時のみ） -->
  <div class="top-bar" class:hidden={!showNav}>
    <span class="live-badge"><span class="dot"></span> LIVE</span>
    <div style="display:flex; gap:8px;">
      <a href="/control" class="btn">⚙ 制御</a>
      <a href="/"        class="btn">← 戻る</a>
    </div>
  </div>

  <!-- 下部 在室情報（常時表示） -->
  <div class="bottom-panel">
    <div class="count-block">
      <div class="count-num">{present.length}</div>
      <div class="count-label">人 在室中</div>
    </div>

    {#if present.length > 0}
      <div class="divider"></div>
      <div class="names-block">
        {#each present as m (m.id)}
          <span class="name-chip">{m.name}</span>
        {/each}
      </div>
    {:else}
      <div class="divider"></div>
      <span class="empty-msg">現在誰もいません</span>
    {/if}
  </div>
</div>
