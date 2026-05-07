<script lang="ts">
  import "../app.css";
  import { page } from "$app/stores";
  $: isCamera = $page.url.pathname === "/camera";
</script>

<div class="min-h-screen {isCamera ? 'bg-black' : 'bg-gray-950 text-gray-100'}">
  {#if !isCamera}
    <!-- ナビゲーションバー -->
    <nav class="border-b border-gray-800 bg-gray-900/80 backdrop-blur sticky top-0 z-50">
      <div class="max-w-5xl mx-auto px-4 h-14 flex items-center justify-between">
        <a href="/" class="flex items-center gap-2 font-bold text-lg tracking-tight">
          <span class="text-2xl">🏠</span>
          <span class="text-white">部室監視システム</span>
        </a>
        <div class="flex items-center gap-6 text-sm">
          <a href="/"          class="text-gray-400 hover:text-white transition-colors">ダッシュボード</a>
          <a href="/register"  class="text-gray-400 hover:text-white transition-colors">メンバー登録</a>
          <a href="/dashboard" class="text-gray-400 hover:text-white transition-colors">在室一覧</a>
          <a href="/camera"    class="text-gray-400 hover:text-white transition-colors">カメラ映像</a>
          <a href="/unknown"   class="text-gray-400 hover:text-white transition-colors">未登録者</a>
          <a href="/control"   class="text-gray-400 hover:text-white transition-colors">システム制御</a>
        </div>
      </div>
    </nav>
    <main class="max-w-5xl mx-auto px-4 py-8">
      <slot />
    </main>
  {:else}
    <slot />
  {/if}
</div>
