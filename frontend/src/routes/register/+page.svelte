<script lang="ts">
  import { onMount, onDestroy, tick } from "svelte";

  const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

  let name = "";
  let videoEl: HTMLVideoElement;
  let canvasEl: HTMLCanvasElement;   // 常にDOMに存在させる（hidden）
  let stream: MediaStream | null = null;

  type Step = "idle" | "camera" | "capturing" | "preview" | "uploading" | "done";
  let step: Step    = "idle";
  let errorMsg      = "";
  let successMsg    = "";
  let captureCount  = 0;
  const TOTAL_SHOTS = 5;
  let blobs: Blob[] = [];
  let previewUrls: string[] = [];

  // カメラ起動
  async function startCamera() {
    errorMsg = "";
    blobs = []; previewUrls = []; captureCount = 0;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      step = "camera";
      await tick();
      videoEl.srcObject = stream;
      await videoEl.play();
    } catch (e: unknown) {
      errorMsg = `カメラエラー: ${(e as DOMException).name} — ${(e as DOMException).message}`;
    }
  }

  // 5枚を自動撮影
  async function startCapture() {
    blobs = []; previewUrls = []; captureCount = 0;
    step = "capturing";
    await tick();

    // step 切り替えで videoEl が新しい要素になるのでストリームを再設定
    if (stream && videoEl) {
      videoEl.srcObject = stream;
      await videoEl.play();
    }

    for (let i = 0; i < TOTAL_SHOTS; i++) {
      await new Promise(r => setTimeout(r, 900));

      canvasEl.width  = videoEl.videoWidth  || 640;
      canvasEl.height = videoEl.videoHeight || 480;
      const ctx = canvasEl.getContext("2d")!;
      ctx.drawImage(videoEl, 0, 0);

      const blob = await new Promise<Blob | null>(r => canvasEl.toBlob(r, "image/jpeg", 0.92));
      if (blob && blob.size > 1000) {
        blobs = [...blobs, blob];
        previewUrls = [...previewUrls, URL.createObjectURL(blob)];
      }
      captureCount = i + 1;
    }

    stopCamera();
    if (blobs.length === 0) {
      errorMsg = "写真の撮影に失敗しました。カメラを確認してください。";
      step = "idle";
      return;
    }
    step = "preview";
  }

  function stopCamera() {
    stream?.getTracks().forEach(t => t.stop());
    stream = null;
  }

  // 登録
  async function submit() {
    if (!name.trim()) { errorMsg = "名前を入力してください"; return; }
    if (!blobs.length) { errorMsg = `写真がありません（${blobs.length}枚）。撮り直してください`; return; }

    step = "uploading";
    errorMsg = "";

    const form = new FormData();
    form.append("name", name.trim());
    blobs.forEach((b, i) => form.append("images", b, `face_${i}.jpg`));

    try {
      const res  = await fetch(`${API_BASE}/register`, { method: "POST", body: form });
      const data = await res.json().catch(() => ({ detail: "レスポンス解析失敗" }));
      if (!res.ok) throw new Error(data.detail ?? `登録失敗: ${res.status}`);
      successMsg = data.message;
      step = "done";
    } catch (e: unknown) {
      errorMsg = e instanceof Error ? e.message : String(e);
      step = "preview";
    }
  }

  function reset() {
    name = ""; blobs = []; previewUrls = [];
    errorMsg = ""; successMsg = ""; captureCount = 0;
    step = "idle";
    stopCamera();
  }

  onDestroy(() => stopCamera());
</script>

<svelte:head><title>メンバー登録 — 部室監視システム</title></svelte:head>

<!-- canvasは常にDOMに存在（hidden） -->
<canvas bind:this={canvasEl} class="hidden"></canvas>

<div class="max-w-lg mx-auto">
  <div class="mb-8">
    <h1 class="text-3xl font-bold text-white">メンバー登録</h1>
    <p class="text-gray-500 text-sm mt-1">{TOTAL_SHOTS} 枚を自動撮影して高精度 embedding を生成します</p>
  </div>

  {#if errorMsg}
    <div class="mb-4 bg-red-950/60 border border-red-800 text-red-300 rounded-lg px-4 py-3 text-sm">
      ⚠️ {errorMsg}
    </div>
  {/if}

  <!-- idle -->
  {#if step === "idle"}
    <div class="bg-gray-900 border border-gray-800 rounded-2xl p-6 space-y-4">
      <div>
        <label class="block text-sm text-gray-400 mb-1" for="name">名前</label>
        <input id="name" type="text" bind:value={name} placeholder="例: 田中 太郎"
               class="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5
                      text-white placeholder-gray-600 focus:outline-none focus:border-sky-500
                      focus:ring-1 focus:ring-sky-500 transition-colors" />
      </div>
      <p class="text-xs text-gray-500">カメラ起動後「撮影開始」を押すと {TOTAL_SHOTS} 枚自動撮影します。正面→左→右と少し顔を動かしてください。</p>
      <button on:click={startCamera} disabled={!name.trim()}
              class="w-full py-3 rounded-xl font-semibold text-sm transition-all
                     bg-sky-600 hover:bg-sky-500 text-white
                     disabled:opacity-40 disabled:cursor-not-allowed">
        📷 カメラを起動
      </button>
    </div>
  {/if}

  <!-- camera -->
  {#if step === "camera"}
    <div class="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
      <div class="relative bg-black aspect-video">
        <!-- svelte-ignore a11y-media-has-caption -->
        <video bind:this={videoEl} autoplay playsinline muted class="w-full h-full object-cover"></video>
        <div class="absolute bottom-3 left-0 right-0 text-center text-xs text-gray-300 bg-black/50 py-1">
          正面 → 少し左 → 少し右と顔を動かしてください
        </div>
      </div>
      <div class="p-4 flex gap-3">
        <button on:click={startCapture}
                class="flex-1 py-2.5 rounded-xl font-semibold text-sm
                       bg-sky-600 hover:bg-sky-500 text-white transition-all">
          📸 撮影開始（{TOTAL_SHOTS}枚）
        </button>
        <button on:click={reset}
                class="px-4 py-2.5 rounded-xl text-sm text-gray-400 hover:text-white
                       border border-gray-700 hover:border-gray-500 transition-colors">
          キャンセル
        </button>
      </div>
    </div>
  {/if}

  <!-- capturing -->
  {#if step === "capturing"}
    <div class="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
      <div class="relative bg-black aspect-video">
        <!-- svelte-ignore a11y-media-has-caption -->
        <video bind:this={videoEl} autoplay playsinline muted class="w-full h-full object-cover"></video>
        <div class="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div class="bg-black/70 rounded-2xl px-10 py-5 text-center">
            <div class="text-5xl font-bold text-white mb-1">{captureCount} / {TOTAL_SHOTS}</div>
            <div class="text-sm text-gray-300">撮影中... 顔を少し動かしてください</div>
          </div>
        </div>
      </div>
    </div>
  {/if}

  <!-- preview -->
  {#if step === "preview"}
    <div class="bg-gray-900 border border-gray-800 rounded-2xl p-6">
      <h2 class="text-base font-semibold text-white mb-4">撮影完了 — {blobs.length} 枚</h2>
      <div class="flex gap-2 mb-6 justify-center flex-wrap">
        {#each previewUrls as url, i}
          <div class="text-center">
            <img src={url} alt="shot {i+1}"
                 class="w-20 h-20 object-cover rounded-lg border border-gray-700" />
            <div class="text-xs text-gray-500 mt-1">{i + 1}</div>
          </div>
        {/each}
      </div>
      <div class="text-sm text-gray-400 mb-6 text-center">
        <span class="text-white font-semibold">{name}</span> として登録します
      </div>
      <div class="flex gap-3">
        <button on:click={submit}
                class="flex-1 py-2.5 rounded-xl font-semibold text-sm
                       bg-emerald-600 hover:bg-emerald-500 text-white transition-all">
          ✓ 登録する（{blobs.length}枚）
        </button>
        <button on:click={startCamera}
                class="px-4 py-2.5 rounded-xl text-sm text-gray-400 hover:text-white
                       border border-gray-700 hover:border-gray-500 transition-colors">
          撮り直す
        </button>
      </div>
    </div>
  {/if}

  <!-- uploading -->
  {#if step === "uploading"}
    <div class="bg-gray-900 border border-gray-800 rounded-2xl p-12 flex flex-col items-center gap-4">
      <div class="w-10 h-10 border-4 border-sky-500 border-t-transparent rounded-full animate-spin"></div>
      <p class="text-gray-400 text-sm">顔データを解析・登録中（{blobs.length} 枚の平均 embedding を生成）...</p>
    </div>
  {/if}

  <!-- done -->
  {#if step === "done"}
    <div class="bg-gray-900 border border-emerald-800/40 rounded-2xl p-12 text-center">
      <div class="text-5xl mb-4">✅</div>
      <h2 class="text-xl font-bold text-white mb-2">登録完了！</h2>
      <p class="text-gray-400 text-sm mb-8">{successMsg}</p>
      <div class="flex gap-3 justify-center">
        <button on:click={reset}
                class="px-6 py-2.5 rounded-xl text-sm font-semibold
                       bg-sky-600 hover:bg-sky-500 text-white transition-all">
          続けて登録
        </button>
        <a href="/" class="px-6 py-2.5 rounded-xl text-sm font-semibold border border-gray-700
                           hover:border-gray-500 text-gray-300 hover:text-white transition-colors">
          ダッシュボードへ
        </a>
      </div>
    </div>
  {/if}
</div>
