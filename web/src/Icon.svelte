<script lang="ts">
export let name:string
const paths:Record<string,string>={
 gear:'M9 5l1-3h4l1 3 2 1 3-.5 2 3.5-2 2v2l2 2-2 3.5-3-.5-2 1-1 3h-4l-1-3-2-1-3 .5L2 15l2-2v-2L2 9l2-3.5 3 .5z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Z',
 settings:'M3 6h4m4 0h10M3 12h11m4 0h3M3 18h6m4 0h8M7 4h4v4H7zM14 10h4v4h-4zM9 16h4v4H9z',
 updates:'M3 12a9 9 0 1 1 2.64 6.36M3 6v6h6m3-5v10m-4-4 4 4 4-4',
 flow:'M3 3v18M21 3v18M3 6c8 0 10 10 18 10M3 17c7 0 11-12 18-12',
 matrix:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 cohort:'M4 4v16h17M8 15v-4m5 4V6m5 9V9',
 models:'M3 18l6-7 4 3 8-10m-6 0h6v6',
 integrations:'M9 7l3-3a5 5 0 0 1 7 7l-3 3M15 17l-3 3a5 5 0 0 1-7-7l3-3M9 15l6-6',
 sources:'M3 6c0-5 18-5 18 0s-18 5-18 0v12c0 5 18 5 18 0V6M3 12c0 5 18 5 18 0',
 history:'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2',
 report:'M5 2h10l4 5v15H5zM9 8h3m-3 5h6m-6 4h6',
 ai:'M13 2c0 7 2 10 9 10-7 0-9 3-9 10 0-7-3-10-10-10 7 0 10-3 10-10ZM4 2v5M2 4.5h4',
 download:'M12 2v14m-5-5 5 5 5-5M3 17v4h18v-4',
 save:'M6 3h12v18l-6-5-6 5z',close:'M5 5l14 14M5 19 19 5',send:'M3 11 21 3l-7 18-3-8-8-2zm8 2L21 3',
}
</script>
<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d={paths[name]}/></svg>
