<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import { subscribeMembers, type MemberDoc } from "$lib/firebase";
  import { deleteMember } from "$lib/api";

  let members: MemberDoc[] = [];
  let loading  = true;
  let unsub: (() => void) | null = null;

  onMount(() => {
    unsub = subscribeMembers((data) => {
      members = data;
      loading  = false;
    });
  });
  onDestroy(() => unsub?.());

  $: present = members.filter(m => m.is_present);
  $: absent  = members.filter(m => !m.is_present);

  function fmt(d: Date | null) {
    if (!d) return "—";
    return d.toLocaleTimeString("ja-JP", { hour: "2-digit", minute: "2-digit" });
  }

  async function handleDelete(id: string, name: string) {
    if (!confirm(`「${name}」を削除しますか？`)) return;
    await deleteMember(id);
  }
</script>

<svelte:head><title>在室状況 — 部室監視システム</title></svelte:head>

<!-- ヘッダー -->
<div class="flex items-end justify-between mb-8">
  <div>
    <h1 class="text-3xl font-bold text-white">在室状況</h1>
    <p class="text-gray-500 text-sm mt-1">Firestore にリアルタイム同期</p>
  </div>
  <a href="/register"
     class="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium transition-all">
    ＋ メンバー登録
  </a>
</div>

{#if loading}
  <div class="flex justify-center py-20">
    <div class="w-8 h-8 border-4 border-sky-500 border-t-transparent rounded-full animate-spin"></div>
  </div>

{:else if members.length === 0}
  <div class="text-center py-24 text-gray-600">
    <div class="text-6xl mb-4">👤</div>
    <p class="text-lg mb-2">まだメンバーが登録されていません</p>
    <a href="/register" class="text-sky-400 hover:underline text-sm">登録画面へ →</a>
  </div>

{:else}
  <!-- サマリー -->
  <div class="grid grid-cols-3 gap-4 mb-8">
    <div class="bg-gray-900 border border-gray-800 rounded-xl p-4">
      <div class="text-3xl font-bold text-emerald-400">{present.length}</div>
      <div class="text-gray-500 text-sm mt-1">在室中</div>
    </div>
    <div class="bg-gray-900 border border-gray-800 rounded-xl p-4">
      <div class="text-3xl font-bold text-gray-500">{absent.length}</div>
      <div class="text-gray-500 text-sm mt-1">退室中</div>
    </div>
    <div class="bg-gray-900 border border-gray-800 rounded-xl p-4">
      <div class="text-3xl font-bold text-white">{members.length}</div>
      <div class="text-gray-500 text-sm mt-1">総メンバー</div>
    </div>
  </div>

  <!-- 在室中 -->
  {#if present.length > 0}
    <section class="mb-8">
      <h2 class="text-sm font-semibold text-emerald-400 mb-3 flex items-center gap-2">
        <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse inline-block"></span>
        在室中
      </h2>
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {#each present as m (m.id)}
          <div class="bg-gray-900 border border-emerald-800/50 rounded-xl p-4 flex items-center gap-3 group">
            <div class="w-10 h-10 rounded-full bg-emerald-900/60 text-emerald-300 font-bold
                        flex items-center justify-center flex-shrink-0 text-lg">
              {m.name[0]}
            </div>
            <div class="min-w-0 flex-1">
              <div class="font-semibold text-white truncate">{m.name}</div>
              <div class="text-xs text-gray-500">入室: {fmt(m.last_seen)}</div>
            </div>
            <span class="text-xs bg-emerald-900/60 text-emerald-300 px-2 py-0.5 rounded-full">在室</span>
            <button on:click={() => handleDelete(m.id, m.name)}
                    class="opacity-0 group-hover:opacity-100 text-gray-600 hover:text-red-400
                           transition-all text-xs ml-1">✕</button>
          </div>
        {/each}
      </div>
    </section>
  {/if}

  <!-- 退室中 -->
  {#if absent.length > 0}
    <section>
      <h2 class="text-sm font-semibold text-gray-600 mb-3">退室中</h2>
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {#each absent as m (m.id)}
          <div class="bg-gray-900/40 border border-gray-800/60 rounded-xl p-4 flex items-center gap-3 opacity-50 group">
            <div class="w-10 h-10 rounded-full bg-gray-800 text-gray-500 font-bold
                        flex items-center justify-center flex-shrink-0 text-lg">
              {m.name[0]}
            </div>
            <div class="min-w-0 flex-1">
              <div class="font-semibold text-gray-400 truncate">{m.name}</div>
              <div class="text-xs text-gray-600">最終: {fmt(m.last_seen)}</div>
            </div>
            <button on:click={() => handleDelete(m.id, m.name)}
                    class="opacity-0 group-hover:opacity-100 text-gray-600 hover:text-red-400
                           transition-all text-xs">✕</button>
          </div>
        {/each}
      </div>
    </section>
  {/if}
{/if}
