<script lang="ts">
  /**
   * 詳細ダッシュボード画面 (/dashboard)
   * 在室一覧 + タイムライン（直近の入退室ログ）
   */
  import { onMount, onDestroy } from "svelte";
  import { subscribeMembers, type MemberDoc } from "$lib/firebase";

  let members: MemberDoc[]    = [];
  let loading                 = true;
  let unsubscribe: (() => void) | null = null;

  type LogEntry = { time: Date; name: string; action: "入室" | "退室" };
  let log: LogEntry[] = [];

  let prevStatuses = new Map<string, boolean>();

  onMount(() => {
    unsubscribe = subscribeMembers((data) => {
      // ステータス変化をログに追加
      data.forEach((m) => {
        const prev = prevStatuses.get(m.id);
        if (prev !== undefined && prev !== m.is_present) {
          log = [
            { time: new Date(), name: m.name, action: m.is_present ? "入室" : "退室" },
            ...log.slice(0, 49),
          ];
        }
        prevStatuses.set(m.id, m.is_present);
      });

      members = data;
      loading  = false;
    });
  });

  onDestroy(() => unsubscribe?.());

  function formatDateTime(d: Date | null): string {
    if (!d) return "—";
    return d.toLocaleString("ja-JP", {
      month:  "2-digit",
      day:    "2-digit",
      hour:   "2-digit",
      minute: "2-digit",
    });
  }

  $: presentCount = members.filter((m) => m.is_present).length;
</script>

<svelte:head>
  <title>在室一覧 — 部室監視システム</title>
</svelte:head>

<div class="mb-8 flex items-end justify-between">
  <div>
    <h1 class="text-3xl font-bold text-white mb-1">在室一覧</h1>
    <p class="text-gray-500 text-sm">Firestore にリアルタイム同期</p>
  </div>
  <a href="/register"
     class="px-4 py-2 rounded-lg text-sm bg-sky-600 hover:bg-sky-500 text-white transition-all font-medium">
    ＋ 登録
  </a>
</div>

{#if loading}
  <div class="flex justify-center py-20">
    <div class="w-8 h-8 border-4 border-sky-500 border-t-transparent rounded-full animate-spin"></div>
  </div>
{:else}
  <div class="grid gap-6 lg:grid-cols-3">
    <!-- メンバーテーブル -->
    <div class="lg:col-span-2">
      <div class="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
        <div class="px-4 py-3 border-b border-gray-800 flex items-center justify-between">
          <span class="text-sm font-semibold text-gray-300">メンバー一覧</span>
          <span class="text-xs text-emerald-400 font-medium">
            {presentCount} / {members.length} 人 在室
          </span>
        </div>
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b border-gray-800 text-gray-500 text-xs">
              <th class="text-left px-4 py-2.5 font-medium">名前</th>
              <th class="text-left px-4 py-2.5 font-medium">ステータス</th>
              <th class="text-left px-4 py-2.5 font-medium">最終確認</th>
            </tr>
          </thead>
          <tbody>
            {#each members as m (m.id)}
              <tr class="border-b border-gray-800/60 hover:bg-gray-800/40 transition-colors">
                <td class="px-4 py-3">
                  <div class="flex items-center gap-2">
                    <div class="w-7 h-7 rounded-full
                                {m.is_present ? 'bg-emerald-900/60 text-emerald-300' : 'bg-gray-800 text-gray-500'}
                                flex items-center justify-center text-xs font-bold flex-shrink-0">
                      {m.name.charAt(0)}
                    </div>
                    <span class="text-white font-medium">{m.name}</span>
                  </div>
                </td>
                <td class="px-4 py-3">
                  {#if m.is_present}
                    <span class="inline-flex items-center gap-1.5 text-xs
                                 bg-emerald-900/40 text-emerald-300 px-2 py-0.5 rounded-full
                                 border border-emerald-800/50">
                      <span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                      在室
                    </span>
                  {:else}
                    <span class="inline-flex items-center gap-1.5 text-xs
                                 bg-gray-800/60 text-gray-500 px-2 py-0.5 rounded-full">
                      <span class="w-1.5 h-1.5 rounded-full bg-gray-600"></span>
                      退室
                    </span>
                  {/if}
                </td>
                <td class="px-4 py-3 text-gray-500 text-xs">
                  {formatDateTime(m.last_seen)}
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
        {#if members.length === 0}
          <div class="text-center py-12 text-gray-600 text-sm">
            メンバーが登録されていません
          </div>
        {/if}
      </div>
    </div>

    <!-- タイムライン -->
    <div class="lg:col-span-1">
      <div class="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
        <div class="px-4 py-3 border-b border-gray-800">
          <span class="text-sm font-semibold text-gray-300">直近のアクティビティ</span>
        </div>
        <div class="divide-y divide-gray-800/60 max-h-[500px] overflow-y-auto">
          {#each log as entry (entry.time.getTime() + entry.name)}
            <div class="px-4 py-3 flex items-start gap-3">
              <span class="mt-0.5 w-5 h-5 rounded-full flex-shrink-0 flex items-center justify-center text-xs
                           {entry.action === '入室' ? 'bg-emerald-900/60 text-emerald-300' : 'bg-red-900/40 text-red-400'}">
                {entry.action === "入室" ? "↑" : "↓"}
              </span>
              <div class="min-w-0">
                <div class="text-white text-sm font-medium truncate">{entry.name}</div>
                <div class="text-xs text-gray-500">{entry.action} · {entry.time.toLocaleTimeString("ja-JP")}</div>
              </div>
            </div>
          {:else}
            <div class="text-center py-8 text-gray-600 text-sm">
              まだアクティビティはありません
            </div>
          {/each}
        </div>
      </div>
    </div>
  </div>
{/if}
