<script setup lang="ts">
// 內嵌線條圖示（不另外裝圖示套件）
defineProps<{ name: 'sun' | 'moon' | 'auto' | 'menu' | 'close' | 'download' | 'expand' | 'collapse' | 'chevron' | 'check' | 'warn' | 'search' | 'help' }>()
</script>

<template>
  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <template v-if="name === 'sun'"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></template>
    <template v-else-if="name === 'moon'"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" /></template>
    <template v-else-if="name === 'auto'"><circle cx="12" cy="12" r="9" /><path d="M12 3v18" /><path d="M12 7a5 5 0 0 1 0 10z" fill="currentColor" stroke="none" /></template>
    <template v-else-if="name === 'menu'"><path d="M4 7h16M4 12h16M4 17h16" /></template>
    <template v-else-if="name === 'close'"><path d="M6 6l12 12M18 6L6 18" /></template>
    <template v-else-if="name === 'download'"><path d="M12 4v11M7 11l5 5 5-5M5 20h14" /></template>
    <template v-else-if="name === 'expand'"><path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5" /></template>
    <template v-else-if="name === 'collapse'"><path d="M4 9h5V4M20 9h-5V4M4 15h5v5M20 15h-5v5" /></template>
    <template v-else-if="name === 'chevron'"><path d="M6 9l6 6 6-6" /></template>
    <template v-else-if="name === 'check'"><path d="M5 12.5l4.5 4.5L19 7.5" /></template>
    <template v-else-if="name === 'warn'"><path d="M12 4l9 16H3z" /><path d="M12 10v4M12 17v.5" /></template>
    <template v-else-if="name === 'help'"><circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17v.5" /></template>
    <template v-else-if="name === 'search'"><circle cx="11" cy="11" r="6" /><path d="M20 20l-4.5-4.5" /></template>
  </svg>
</template>
