<script setup lang="ts">
// 圖表說明對話框（原生 <dialog>：Esc 關閉、焦點鎖在框內、背景不能操作）。Almanac：直角、無陰影、上緣 2px 墨線。
import { ref, watch, nextTick } from 'vue'
import AppIcon from '../AppIcon.vue'
import type { HelpEntry } from './chartHelp'

const props = defineProps<{ entry: HelpEntry | null; title: string }>()
const emit = defineEmits<{ close: [] }>()
const dlg = ref<HTMLDialogElement | null>(null)

watch(() => props.entry, async (e) => {
  await nextTick()
  if (!dlg.value) return
  if (e && !dlg.value.open) dlg.value.showModal()
  if (!e && dlg.value.open) dlg.value.close()
})
// 點對話框外面（::backdrop）也關閉
function onClick(ev: MouseEvent) {
  if (ev.target === dlg.value) dlg.value?.close()
}
</script>

<template>
  <dialog ref="dlg" class="help-dialog" :aria-label="`說明：${title}`" @close="emit('close')" @click="onClick">
    <div v-if="entry" class="inner">
      <header class="head">
        <h2>{{ title }}</h2>
        <button class="icon-btn" type="button" aria-label="關閉說明" autofocus @click="dlg?.close()"><AppIcon name="close" /></button>
      </header>
      <p class="short">{{ entry.short }}</p>
      <template v-if="entry.guide">
        <section>
          <h3>這張圖是什麼</h3>
          <p>{{ entry.guide.what }}</p>
        </section>
        <section>
          <h3>怎麼看</h3>
          <ol>
            <li v-for="(s, i) in entry.guide.howToRead" :key="i">{{ s }}</li>
          </ol>
        </section>
        <section v-if="entry.guide.caution?.length">
          <h3>注意</h3>
          <ul>
            <li v-for="(s, i) in entry.guide.caution" :key="i">{{ s }}</li>
          </ul>
        </section>
      </template>
      <p class="foot">開獎為隨機，統計不能預測中獎。</p>
    </div>
  </dialog>
</template>

<style scoped>
.help-dialog {
  width: min(640px, calc(100vw - 2 * var(--gutter)));
  max-height: min(85dvh, 760px);
  padding: 0; border: 0; border-top: var(--rule-bar) solid var(--c-ink); border-radius: 0;
  background: var(--c-sheet); color: var(--c-ink-2);
}
.help-dialog::backdrop { background: rgba(6, 14, 21, 0.45); }
.inner { padding: var(--space-md) var(--space-lg) var(--space-lg); }
.head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-sm); padding-bottom: var(--space-xs); border-bottom: var(--rule-hair) solid var(--c-rule); }
.head h2 { font-size: var(--text-lg); padding-top: 6px; }
.short { margin-top: var(--space-sm); color: var(--c-ink); font-size: var(--text-base); }
section { margin-top: var(--space-md); }
h3 { font-size: var(--text-base); padding-bottom: var(--space-2xs); border-bottom: var(--rule-bar) solid var(--c-rule-2); margin-bottom: var(--space-xs); }
/* 清單：編號／圓點放在內文邊界之內（不用 ::marker，等寬字的「1.」會凸出去） */
ol, ul { margin: 0; padding: 0; list-style: none; }
ol { counter-reset: step; }
li { position: relative; padding-left: 1.75em; }
li + li { margin-top: var(--space-2xs); }
ol > li { counter-increment: step; }
ol > li::before { content: counter(step) '.'; position: absolute; left: 0; font-family: var(--font-mono); font-variant-numeric: tabular-nums; color: var(--c-muted); }
ul > li::before { content: '・'; position: absolute; left: 0; width: 1.25em; text-align: center; color: var(--c-muted); }
.foot { margin-top: var(--space-lg); padding-top: var(--space-xs); border-top: var(--rule-hair) solid var(--c-rule); color: var(--c-muted); font-size: var(--text-sm); }
@media (max-width: 40rem) {
  /* 手機：貼底的面板，比較好單手讀、好關 */
  .help-dialog { width: 100vw; max-width: 100vw; margin: auto 0 0; max-height: 88dvh; }
  .inner { padding: var(--space-sm) var(--space-md) calc(var(--space-lg) + env(safe-area-inset-bottom)); }
  .short, section p, li { font-size: var(--text-base); line-height: 1.75; }
  .foot { line-height: 1.6; }
}
</style>
