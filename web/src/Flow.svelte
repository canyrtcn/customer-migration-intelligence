<script lang="ts">
 import {t,locale,percent} from './i18n'
import {onMount} from 'svelte'
import {init,use,type ECharts} from 'echarts/core'
import {SankeyChart} from 'echarts/charts'
import {SVGRenderer} from 'echarts/renderers'
import {TooltipComponent} from 'echarts/components'
use([SankeyChart,SVGRenderer,TooltipComponent])
export let snapshot:any
export let selected=''
export let aggregated=false
export let choose:(s:string)=>void
let host:HTMLDivElement,chart:ECharts
const labels=[$t("Highly active","Yüksek aktif"),$t("Active","Aktif"),$t("Cooling","Soğuyan"),$t("Dormant","Hareketsiz"),$t("First seen","İlk gözlem"),$t("Reobserved","Yeniden izlenen"),$t("Closed","Kapanış"),$t("Lost to follow-up","İzlem kaybı")]
const colors=['#002FA7','#3167DF','#7799E1','#45556F','#93A1BC','#A7B0C5','#222','gray']
function draw(c:ECharts,m:any,pick:string,summed:boolean){
  const unit=summed?$t(' observations',' gözlem'):$t(' customers',' kişi')
  if(!c||!m.matrix)return
  const edges:any[]=[],counts=new Map<string,number>()
  const tiny=c.getWidth()<470
  function edge(i:number,j:number,n:number){
    if(!n)return
    const source='a'+i,target='b'+j
    const code=i<4&&j<4?'HACD'[i]+'HACD'[j]:''
    counts.set(source,(counts.get(source)||0)+n)
    counts.set(target,(counts.get(target)||0)+n)
    edges.push({source,target,value:n,code,lineStyle:{color:colors[i],opacity:pick?(pick===code ? .86 : .095):.39}})
  }
  for(let i=0;i<4;i++){
    m.matrix[i].forEach((n:number,j:number)=>edge(i,j,n))
    edge(4,i,m.flow.new[i]);edge(5,i,m.flow.back[i]);edge(i,6,m.flow.exit[i]);edge(i,7,m.flow.lost[i])
  }
  const nodes=[...counts].sort().map(([name,n])=>{
    const i=Number(name[1]),left=name[0]==='a'
    return {name,depth:left?0:1,itemStyle:{color:colors[i]},label:{position:left?'left':'right',distance:tiny?6:12,
     formatter:(tiny?'HACD'[i]||labels[i].split(' ')[0]:labels[i])+'\n'+n.toLocaleString($locale)}}
  })
  const margin=tiny?56:112
  c.setOption({animation:false,
    tooltip:{trigger:'item',renderMode:'richText',confine:true,formatter:(x:any)=>x.data.source?
     labels[+x.data.source[1]]+' → '+labels[+x.data.target[1]]+'   '+x.data.value+unit:labels[+x.name[1]]+'   '+counts.get(x.name)+unit},
    series:[{type:'sankey',animation:false,top:20,bottom:22,left:margin,right:margin,nodeWidth:10,nodeGap:30,layoutIterations:0,
     draggable:false,label:{color:'#17223A',fontSize:tiny?11:13,fontFamily:'Helvetica Neue, Arial',lineHeight:17,fontWeight:600},
     emphasis:{focus:'adjacency',lineStyle:{opacity:.75}},data:nodes,links:edges,lineStyle:{curveness:.56}}]})
}
onMount(()=>{
  chart=init(host,undefined,{renderer:'svg'})
  chart.on('click',(e:any)=>{if(e.data.code)choose(e.data.code)})
  const observer=new ResizeObserver(()=>{chart.resize();draw(chart,snapshot,selected,aggregated)})
  observer.observe(host)
  return ()=>{observer.disconnect();chart.dispose()}
})
$: draw(chart,snapshot,selected,aggregated)
</script>
<div bind:this={host} class="sankey" role="img" aria-label={aggregated?$t('Sum of adjacent monthly customer flows','Ardışık aylık müşteri akışlarının toplamı'):$t('Customer flows between two months. See the transition table for counts.','İki ay arasındaki müşteri akışları. Sayılar geçiş tablosunda da bulunur.')}></div>
