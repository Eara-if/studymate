<script setup lang="ts">
const paths = {
  mail:'M3 5h18v14H3z M3 6l9 7 9-7',
  lock:'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3',
  eye:'M2 12Q12-3 22 12 12 27 2 12Z M15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0',
  hidden:'M3 3l18 18M8 6Q16 2 22 12l-3 4M5 8l-3 4q6 9 14 6',
  go:'M4 12h16m-7-7 7 7-7 7', back:'M20 12H4m7-7-7 7 7 7',
  key:'M13 7a5 5 0 1 0 4 5l5-5V2h-5l-4 5ZM8 15h.1',
  book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5Q17 3 12 6v14',
  people:'M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 21v-2a8 6 0 0 1 16 0v2m0-17q6 4 0 8m1 2q4 2 3 6',
  logout:'M10 3H4v18h6m-1-9h13m-5-5 5 5-5 5',
  plus:'M12 4v16M4 12h16',
  plan:'M3 6h18v15H3zM7 3v6m10-6v6M3 11h18m-13 5 2 2 5-5',
  review:'M4 11a8 8 0 1 1 1 6M3 5v6h6m3-3v5l3 1',
  pencil:'M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4',
  trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  upload:'M4 15v5h16v-5M12 16V3m-5 5 5-5 5 5',
  folder:'M2 5h8l2 3h10l-2 12H4zM3 11h18',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  check:'M4 12l5 5 11-11',
  close:'M5 5l14 14M5 19 19 5',
  down:'M6 9l6 6 6-6'
}
defineProps<{ name: keyof typeof paths; size?: number }>()
</script>
<template>
  <svg :width="size || 20" :height="size || 20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name]"/></svg>
</template>
