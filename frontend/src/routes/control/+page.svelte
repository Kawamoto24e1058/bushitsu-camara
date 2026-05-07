<script lang="ts">
  import { onMount, onDestroy } from "svelte";

  const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

  // ── デーモン状態 ──
  let running  = false;
  let pid: number | null = null;
  let loading  = true;
  let errorMsg = "";
  let isCloud  = false;   // クラウドモード（デーモン操作不可）

  // ── ログ ──
  let logLines: string[]  = [];
  let logOffset           = 0;
  let logEl: HTMLDivElement;
  let autoScroll          = true;

  let statusInterval: ReturnType<typeof setInterval>;
  let logInterval:    ReturnType<typeof setInterval>;

  // ── ドアゾーン設定 ──
  let canvasEl: HTMLCanvasElement;
  let snapshotImg: HTMLImageElement;
  let snapshotLoaded  = false;
  let zoneSaved       = false;
  let zoneMsg         = "";
  let currentZone: { x: number; y: number; w: number; h: number; img_w: number; img_h: number } | null = null;

  // 描画状態
  let drawing    = false;
  let startX     = 0;
  let startY     = 0;
  let rect       = { x: 0, y: 0, w: 0, h: 0 };  // canvas座標
  let hasRect    = false;

  // ── ステータス取得 ──
  async function fetchStatus() {
    try {
      const res  = await fetch(`${API_BASE}/daemon/status`);
      const data = await res.json();
      running = data.running;
      pid     = data.pid;
      isCloud = !!data.cloud;
    } catch { /* 無視 */ } finally {
      loading = false;
    }
  }

  // ── ログ取得（差分）──
  async function fetchLogs() {
    try {
      const res  = await fetch(`${API_BASE}/daemon/logs?offset=${logOffset}`);
      const data = await res.json();
      if (data.lines?.length) {
        logLines  = [...logLines, ...data.lines].slice(-500);
        logOffset = data.total;
        if (autoScroll && logEl) {
          await new Promise(r => setTimeout(r, 30));
          logEl.scrollTop = logEl.scrollHeight;
        }
      }
    } catch { /* 無視 */ }
  }

  // ── 起動 / 停止 ──
  async function handleStart() {
    errorMsg = ""; loading = true;
    try {
      await fetch(`${API_BASE}/daemon/start`, { method: "POST" });
      await fetchStatus();
    } catch (e: unknown) {
      errorMsg = e instanceof Error ? e.message : String(e);
    } finally { loading = false; }
  }

  async function handleStop() {
    errorMsg = ""; loading = true;
    try {
      await fetch(`${API_BASE}/daemon/stop`, { method: "POST" });
      await fetchStatus();
    } catch (e: unknown) {
      errorMsg = e instanceof Error ? e.message : String(e);
    } finally { loading = false; }
  }

  function clearLogs() {
    logLines = []; logOffset = 0;
  }

  function lineClass(line: string): string {
    if (line.includes("ERROR") || line.includes("エラー")) return "text-red-400";
    if (line.includes("WARNING") || line.includes("警告"))  return "text-yellow-400";
    if (line.includes("入室") || line.includes("✅"))        return "text-emerald-400";
    if (line.includes("退室") || line.includes("🚪"))        return "text-orange-400";
    if (line.includes("照合結果"))                           return "text-sky-400";
    if (line.includes("ドアゾーン") || line.includes("👀"))  return "text-purple-400";
    return "text-gray-400";
  }

  // ── ゾーン設定 ──
  async function loadCurrentZone() {
    try {
      const res  = await fetch(`${API_BASE}/setup/doorzone`);
      const data = await res.json();
      currentZone = data.zone ?? null;
    } catch { /* 無視 */ }
  }

  async function loadSnapshot() {
    snapshotLoaded = false;
    zoneMsg = "";
    const ts = Date.now();
    snapshotImg.src = `${API_BASE}/setup/snapshot?t=${ts}`;
  }

  function onSnapshotLoad() {
    snapshotLoaded = true;
    canvasEl.width  = snapshotImg.naturalWidth  || 640;
    canvasEl.height = snapshotImg.naturalHeight || 480;
    hasRect = false;
    redrawCanvas();

    // 既存ゾーンを表示
    if (currentZone) {
      const sx = canvasEl.width  / currentZone.img_w;
      const sy = canvasEl.height / currentZone.img_h;
      rect = {
        x: currentZone.x * sx,
        y: currentZone.y * sy,
        w: currentZone.w * sx,
        h: currentZone.h * sy,
      };
      hasRect = true;
      drawRect();
    }
  }

  function redrawCanvas() {
    const ctx = canvasEl.getContext("2d")!;
    ctx.drawImage(snapshotImg, 0, 0, canvasEl.width, canvasEl.height);
  }

  function getCanvasPos(e: MouseEvent) {
    const r = canvasEl.getBoundingClientRect();
    return {
      x: (e.clientX - r.left) * (canvasEl.width  / r.width),
      y: (e.clientY - r.top)  * (canvasEl.height / r.height),
    };
  }

  function onMouseDown(e: MouseEvent) {
    const p = getCanvasPos(e);
    startX  = p.x;
    startY  = p.y;
    drawing = true;
    hasRect = false;
  }

  function onMouseMove(e: MouseEvent) {
    if (!drawing) return;
    const p = getCanvasPos(e);
    rect = {
      x: Math.min(startX, p.x),
      y: Math.min(startY, p.y),
      w: Math.abs(p.x - startX),
      h: Math.abs(p.y - startY),
    };
    drawRect();
  }

  function onMouseUp() {
    drawing = false;
    if (rect.w > 10 && rect.h > 10) {
      hasRect = true;
    }
  }

  function drawRect() {
    const ctx = canvasEl.getContext("2d")!;
    // まずスナップショット画像を再描画
    ctx.drawImage(snapshotImg, 0, 0, canvasEl.width, canvasEl.height);
    if (rect.w <= 0 || rect.h <= 0) return;

    // 半透明塗り
    ctx.fillStyle = "rgba(139, 92, 246, 0.18)";
    ctx.fillRect(rect.x, rect.y, rect.w, rect.h);

    // 枠線
    ctx.strokeStyle = "#a78bfa";
    ctx.lineWidth   = 2;
    ctx.strokeRect(rect.x, rect.y, rect.w, rect.h);

    // ラベル
    ctx.fillStyle = "#a78bfa";
    ctx.font      = "bold 14px sans-serif";
    ctx.fillText("ドアゾーン", rect.x + 6, rect.y + 20);
  }

  async function saveZone() {
    if (!hasRect || !snapshotLoaded) return;
    zoneMsg = "";
    const imgW = canvasEl.width;
    const imgH = canvasEl.height;
    const body = {
      zone: { x: rect.x, y: rect.y, w: rect.w, h: rect.h, img_w: imgW, img_h: imgH }
    };
    try {
      await fetch(`${API_BASE}/setup/doorzone`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      currentZone = body.zone;
      zoneSaved   = true;
      zoneMsg = "✅ ドアゾーンを保存しました";
      setTimeout(() => { zoneSaved = false; }, 3000);
    } catch (e) {
      zoneMsg = "❌ 保存に失敗しました";
    }
  }

  async function resetZone() {
    try {
      await fetch(`${API_BASE}/setup/doorzone`, { method: "DELETE" });
      currentZone = null;
      hasRect     = false;
      zoneMsg = "ゾーンをリセットしました";
      rect    = { x: 0, y: 0, w: 0, h: 0 };
      if (snapshotLoaded) redrawCanvas();
    } catch { /* 無視 */ }
  }

  onMount(async () => {
    fetchStatus();
    fetchLogs();
    statusInterval = setInterval(fetchStatus, 3000);
    logInterval    = setInterval(fetchLogs,   1500);
    await loadCurrentZone();
  });
  onDestroy(() => {
    clearInterval(statusInterval);
    clearInterval(logInterval);
  });
</script>

<svelte:head><title>システム制御 — 部室監視システム</title></svelte:head>

<div class="max-w-3xl mx-auto space-y-6">
  <div>
    <h1 class="text-3xl font-bold text-white">システム制御</h1>
    <p class="text-gray-500 text-sm mt-1">顔認識デーモンの起動・停止・ドアゾーン設定</p>
  </div>

  {#if errorMsg}
    <div class="bg-red-950/60 border border-red-800 text-red-300 rounded-lg px-4 py-3 text-sm">
      ⚠️ {errorMsg}
    </div>
  {/if}

  <!-- デーモン状態 & 操作 -->
  <div class="bg-gray-900 border border-gray-800 rounded-2xl p-5 flex items-center justify-between">
    <div>
      <div class="text-sm text-gray-400 mb-1">デーモン状態</div>
      {#if isCloud}
        <div class="flex items-center gap-2">
          <span class="w-2.5 h-2.5 rounded-full bg-gray-600"></span>
          <span class="text-gray-500 font-semibold">クラウドモード</span>
        </div>
      {:else if loading}
        <div class="flex items-center gap-2 text-gray-500 text-sm">
          <div class="w-4 h-4 border-2 border-gray-500 border-t-transparent rounded-full animate-spin"></div>
          確認中...
        </div>
      {:else if running}
        <div class="flex items-center gap-2">
          <span class="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse"></span>
          <span class="text-emerald-400 font-semibold">稼働中</span>
          {#if pid}<span class="text-gray-600 text-xs ml-1">PID {pid}</span>{/if}
        </div>
      {:else}
        <div class="flex items-center gap-2">
          <span class="w-2.5 h-2.5 rounded-full bg-gray-600"></span>
          <span class="text-gray-500 font-semibold">停止中</span>
        </div>
      {/if}
    </div>
    {#if !isCloud}
      <div class="flex gap-2">
        {#if running}
          <button on:click={handleStop} disabled={loading}
                  class="px-5 py-2.5 rounded-xl font-semibold text-sm bg-red-700 hover:bg-red-600
                         text-white transition-all disabled:opacity-40">
            ■ 停止
          </button>
        {:else}
          <button on:click={handleStart} disabled={loading}
                  class="px-5 py-2.5 rounded-xl font-semibold text-sm bg-emerald-600 hover:bg-emerald-500
                         text-white transition-all disabled:opacity-40">
            ▶ 起動
          </button>
        {/if}
      </div>
    {:else}
      <p class="text-xs text-gray-600">部室PCから起動.bat を実行してください</p>
    {/if}
  </div>

  <!-- ドアゾーン設定 -->
  <div class="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
    <div class="px-5 py-4 border-b border-gray-800 flex items-center justify-between">
      <div>
        <span class="text-sm font-semibold text-gray-300">ドアゾーン設定</span>
        <p class="text-xs text-gray-500 mt-0.5">
          ドアの位置を範囲指定すると退室を即座に検知できます
        </p>
      </div>
      <div class="flex items-center gap-2">
        {#if currentZone}
          <span class="text-xs px-2.5 py-1 rounded-full bg-purple-900/50 text-purple-300 border border-purple-800">
            ✓ 設定済み
          </span>
        {:else}
          <span class="text-xs px-2.5 py-1 rounded-full bg-gray-800 text-gray-500">
            未設定
          </span>
        {/if}
      </div>
    </div>

    <div class="p-5 space-y-4">
      <!-- 手順説明 -->
      <div class="text-xs text-gray-500 space-y-1">
        <p>① 「スナップショット取得」でカメラ画像を取得</p>
        <p>② 画像上でドアの位置をドラッグして選択</p>
        <p>③ 「保存」を押す（デーモン再起動不要）</p>
      </div>

      <!-- スナップショット取得ボタン -->
      <button on:click={loadSnapshot}
              class="px-4 py-2 rounded-lg text-sm bg-gray-800 hover:bg-gray-700
                     text-gray-300 transition-colors border border-gray-700">
        📷 スナップショット取得
      </button>

      <!-- 画像ロード用（非表示）-->
      <img bind:this={snapshotImg} on:load={onSnapshotLoad} alt="" style="display:none" />

      <!-- キャンバス（画像 + 矩形を一緒に描画） display で表示切替 -->
      <div class="rounded-xl overflow-hidden bg-black"
           style="display: {snapshotLoaded ? 'block' : 'none'}">
        <canvas bind:this={canvasEl}
                style="width:100%; display:block; cursor:crosshair;"
                on:mousedown={onMouseDown}
                on:mousemove={onMouseMove}
                on:mouseup={onMouseUp}
                on:mouseleave={onMouseUp}>
        </canvas>
      </div>

      <!-- まだロードしていない時のプレースホルダー -->
      {#if !snapshotLoaded}
        <div class="h-40 rounded-xl bg-gray-950 border border-gray-800 flex items-center
                    justify-content-center text-gray-600 text-sm text-center">
          <span class="m-auto">スナップショットを取得してください</span>
        </div>
      {/if}

      <!-- ゾーンメッセージ -->
      {#if zoneMsg}
        <p class="text-sm {zoneSaved ? 'text-emerald-400' : 'text-gray-400'}">{zoneMsg}</p>
      {/if}

      <!-- 保存 / リセット -->
      <div class="flex gap-3">
        <button on:click={saveZone}
                disabled={!hasRect}
                class="px-5 py-2 rounded-xl text-sm font-semibold
                       bg-purple-700 hover:bg-purple-600 text-white
                       transition-all disabled:opacity-30 disabled:cursor-not-allowed">
          保存
        </button>
        {#if currentZone}
          <button on:click={resetZone}
                  class="px-5 py-2 rounded-xl text-sm font-semibold
                         bg-gray-800 hover:bg-gray-700 text-gray-300
                         transition-all border border-gray-700">
            ゾーンをリセット
          </button>
        {/if}
      </div>
    </div>
  </div>

  <!-- ログビューア -->
  <div class="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
    <div class="px-4 py-3 border-b border-gray-800 flex items-center justify-between">
      <span class="text-sm font-semibold text-gray-300">リアルタイムログ</span>
      <div class="flex items-center gap-3">
        <label class="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer">
          <input type="checkbox" bind:checked={autoScroll} class="accent-sky-500" />
          自動スクロール
        </label>
        <button on:click={clearLogs}
                class="text-xs text-gray-600 hover:text-gray-400 transition-colors">
          クリア
        </button>
      </div>
    </div>
    <div bind:this={logEl}
         class="font-mono text-xs leading-5 p-4 h-96 overflow-y-auto bg-gray-950/60">
      {#if logLines.length === 0}
        <div class="text-gray-600 text-center py-8">
          {running ? 'ログ取得中...' : 'デーモンを起動するとログがここに表示されます'}
        </div>
      {:else}
        {#each logLines as line}
          <div class={lineClass(line)}>{line}</div>
        {/each}
      {/if}
    </div>
  </div>

  <!-- 使い方 -->
  <div class="bg-gray-900 border border-gray-800 rounded-2xl p-5 text-sm text-gray-500 space-y-1.5">
    <p>▶ <span class="text-gray-300">起動</span>：カメラで顔認識を開始。入退室を検知して Discord に通知します。</p>
    <p>■ <span class="text-gray-300">停止</span>：カメラを解放します。メンバー登録時は停止してから行ってください。</p>
    <p>🟣 <span class="text-gray-300">ドアゾーン</span>：設定するとドア通過で即座に退室を検知します。</p>
  </div>
</div>

<style>
  canvas {
    /* キャンバスの上に重ねて表示するため */
    position: relative;
    z-index: 1;
  }
</style>
