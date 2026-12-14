<script setup lang="ts">
defineProps<{ id: string }>()
</script>
<template>
  <svg class="art" viewBox="0 0 220 128" aria-hidden="true" fill="none" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="112" cy="64" r="55" fill="white" opacity=".5"/>
    <path d="M41 30v12m-6-6h12m135 35v15m-7-7h14" stroke="#fff" stroke-width="4"/>
    <circle cx="161" cy="19" r="5" fill="#fff"/><circle cx="57" cy="97" r="5" fill="currentColor" opacity=".5"/>
    <g v-if="id==='sample-course'" transform="rotate(-8 110 64)">
      <rect x="69" y="23" width="88" height="85" rx="12" fill="#4d64df"/>
      <rect x="65" y="18" width="88" height="84" rx="12" fill="#fff"/>
      <path stroke="#dce4ff" stroke-width="2" d="M68 41h82M68 59h82M68 77h82M92 21v78m18-78v78m18-78v78"/>
      <path stroke="#667de3" stroke-width="3" d="M78 33v55h59"/>
      <path stroke="#3e63e0" stroke-width="6" d="M78 72q19-52 35-17t29-12"/>
      <circle cx="113" cy="55" r="6" fill="#ffab31"/>
      <path d="M129 103l42-63" stroke="#ffb53e" stroke-width="12"/><path d="M129 103l-5 10" stroke="#263b83" stroke-width="5"/>
    </g>
    <g v-else-if="id==='physics'" stroke="#7f57db" stroke-width="4.5">
      <ellipse cx="111" cy="64" rx="60" ry="23"/>
      <ellipse cx="111" cy="64" rx="60" ry="23" transform="rotate(60 111 64)"/>
      <ellipse cx="111" cy="64" rx="60" ry="23" transform="rotate(-60 111 64)"/>
      <circle cx="111" cy="64" r="13" fill="#ffa827" stroke="white" stroke-width="3"/>
      <circle cx="82" cy="15" r="6" fill="white"/><circle cx="166" cy="72" r="6" fill="white"/>
    </g>
    <g v-else-if="id==='data-structures'" stroke="#159985" stroke-width="5">
      <path d="M110 37v23m-44 19V60h88v19m-44-19v20"/>
      <rect x="89" y="14" width="42" height="34" rx="9" fill="#1eb69a"/>
      <rect x="49" y="78" width="34" height="29" rx="7" fill="white"/>
      <rect x="93" y="78" width="34" height="29" rx="7" fill="#ffca61" stroke="#ec9e32"/>
      <rect x="137" y="78" width="34" height="29" rx="7" fill="white"/>
      <path stroke="#fff" stroke-width="3" d="M103 26l-5 5 5 5m14-10 5 5-5 5"/>
    </g>
    <g v-else>
      <path fill="#f89934" d="M55 104V33q0-9 10-9h35l13 14h48q7 0 7 8v58Z"/>
      <g transform="rotate(-9 106 60)">
        <rect x="75" y="14" width="69" height="81" rx="7" fill="#fff"/>
        <path stroke="#7192e9" stroke-width="5" d="M88 29h18m-18 13h40M88 55h33"/>
      </g>
      <path fill="#ffbf49" d="M55 107l13-46q2-5 9-5h99q7 0 4 9l-12 39q-2 4-8 4Z"/>
      <path stroke="#fff" stroke-width="5" d="M103 81h26m-13-13v26"/>
    </g>
  </svg>
</template>
<style scoped>.art { display:block; width:100%; height:100%; }</style>
