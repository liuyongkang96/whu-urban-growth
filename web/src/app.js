import 'ol/ol.css';
import './app.css';
import Map from 'ol/Map.js';
import View from 'ol/View.js';
import Feature from 'ol/Feature.js';
import GeoJSON from 'ol/format/GeoJSON.js';
import {fromExtent} from 'ol/geom/Polygon.js';
import Point from 'ol/geom/Point.js';
import CircleGeometry from 'ol/geom/Circle.js';
import {getCenter,containsCoordinate,containsExtent} from 'ol/extent.js';
import DragBox from 'ol/interaction/DragBox.js';
import ImageLayer from 'ol/layer/Image.js';
import TileLayer from 'ol/layer/Tile.js';
import OSM from 'ol/source/OSM.js';
import {Attribution,ScaleLine} from 'ol/control.js';
import VectorLayer from 'ol/layer/Vector.js';
import VectorSource from 'ol/source/Vector.js';
import ImageStatic from 'ol/source/ImageStatic.js';
import {Circle,Fill,Stroke,Style} from 'ol/style.js';
import {transformExtent,fromLonLat,toLonLat} from 'ol/proj.js';
import basemaps from './basemaps.json';
import {fetchJson} from './api.js';
import {setupLayers} from './layers.js';

const $=id=>document.getElementById(id);
const source=new VectorSource(), selection=new VectorSource();
const placeSource=new VectorSource();
const facilitySource=new VectorSource();
const placeStyle=new Style({image:new Circle({radius:7,fill:new Fill({color:'#e09427'}),stroke:new Stroke({color:'#fff',width:2})})});
const facilityStyle=new Style({fill:new Fill({color:'#2476bd20'}),stroke:new Stroke({color:'#2476bd',width:2})});
const worldView=new View({center:[0,0],zoom:10,minZoom:3,maxZoom:19,enableRotation:false});
const projection={dataProjection:'EPSG:4326',featureProjection:'EPSG:3857'};
const format=new GeoJSON(), indexed=new globalThis.Map();
const style=(color,border,width)=>new Style({fill:new Fill({color}),stroke:new Stroke({color:border,width})});
const styles={pred:style('#c65929','#fff',1),actual:style('#20664d','#fff',1),selected:style('#f2d779','#222e25',3),box:style('#265b4912','#245e46',2)};
let data, analysis=null, futureData=null, futureMode=false, candidateData=null, historicalCredit='',
  timelineData=null,timelineMode=false,timelineSegment='evolution',timelineYear=2015,
  analysisMode=false, box=null, selected=null, reveal=false, drawing=false, inRange=[], shown=[], reviewRows=[], count=10;
const fillCache=new globalThis.Map();
const futureIndex=new globalThis.Map(),futureStyles=new globalThis.Map(),candidatePoi=new globalThis.Map();
const timelineStyles=new globalThis.Map();
function timelineValue(id){
  const series=timelineData?.rows[id]?.[timelineSegment],start=timelineSegment==='evolution'?2010:2016;
  if(!series)return null;
  const index=timelineYear-start;
  return {cover:series[index],gain:index===0?series[index]:series[index]-series[index-1]};
}
function timelineStyle(feature){
  const id=feature.get('grid_id'),item=timelineValue(id);if(!item)return;
  if(selected===id)return styles.selected;
  const bucket=Math.min(9,Math.floor(Math.sqrt(Math.max(item.gain,0)/.05)*10));
  if(!item.gain)return;
  if(!timelineStyles.has(bucket))timelineStyles.set(bucket,style(`hsl(${195-bucket*17} 74% ${94-bucket*5}%)`,'#ffffff88',.3));
  return timelineStyles.get(bucket);
}
function futureStyle(feature){
  const row=futureIndex.get(feature.get('grid_id'));if(!row)return;
  if(selected===row.id)return styles.selected;
  if(row.pred_km2<=0)return;
  const maximum=futureData.rows[0].pred_km2||1;
  const bucket=Math.min(9,Math.floor(Math.sqrt(row.pred_km2/maximum)*10));
  if(!futureStyles.has(bucket))futureStyles.set(bucket,style(`hsl(${45-bucket*4} 78% ${95-bucket*5}%)`,'#ffffff88',.3));
  return futureStyles.get(bucket);
}
function analysisStyle(feature){
  const item=analysis?.[feature.get('grid_id')];if(!item)return;
  if(selected===feature.get('grid_id'))return styles.selected;
  const metric=$('metric').value, model=$('analysisModel').value;
  const value=metric==='cover'?item.history[3][1]:metric==='obs'?item.obs:metric==='error'?item.pred[model]-item.obs:item.pred[model];
  const intensity=Math.min(Math.abs(value)/(metric==='cover'?1:metric==='error'?.3:.4),1);
  const bucket=Math.round(intensity*9), sign=value<0?'low':'high', key=metric+':'+sign+':'+bucket;
  if(!fillCache.has(key)){
    const color=metric==='error'?(value<0?`hsl(210 65% ${96-bucket*5}%)`:`hsl(12 75% ${96-bucket*5}%)`):`hsl(${160-bucket*12} 60% ${95-bucket*5}%)`;
    fillCache.set(key,style(color,'#ffffff55',.3));
  }
  return fillCache.get(key);
}
function makePanel(id,observed){
  const base=new TileLayer({source:new OSM(),preload:0});
  const bottom=new ImageLayer();
  const mesh=new VectorLayer({source,visible:false,style:style('#dfe7db70','#bcc9be',0.55)});
  const marks=new VectorLayer({source,style:f=>{
    if(timelineMode)return timelineStyle(f);
    if(futureMode)return futureStyle(f);
    if(analysisMode)return analysisStyle(f);
    const row=indexed.get(f.get('grid_id'));
    if(!row||box&&!containsCoordinate(box,row.center))return;
    if(selected===row.id)return styles.selected;
    const rank=observed?row.actual:row.pred;
    if(rank!==null&&rank<=count)return observed?styles.actual:styles.pred;
  }});
  const places=new VectorLayer({source:placeSource,style:placeStyle});
  const facilities=new VectorLayer({source:facilitySource,style:facilityStyle});
  const map=new Map({target:id,view:worldView,layers:[base,bottom,mesh,new VectorLayer({source:selection,style:styles.box}),marks,facilities,places],controls:[new Attribution({collapsible:false}),new ScaleLine({units:'metric'})]});
  map.on('singleclick',event=>{
    const feature=map.forEachFeatureAtPixel(event.pixel,f=>f,{layerFilter:l=>l===marks});
    if(feature)select(feature.get('grid_id'),false);
  });
  return {map,base,bottom,mesh,marks,places,facilities};
}
const left=makePanel('map',false),right=makePanel('compare',true),panels=[left,right];
const resetOverlays=setupLayers(panels);
function updateBase(){
  const local=$('baseMode').value==='local';
  for(const panel of panels){panel.base.setVisible(!local);panel.bottom.setVisible(Boolean(panel.bottom.getSource())&&(local||$('showHistory').checked));}
  $('historyControls').hidden=local;
  $('baseStatus').textContent=local?'本地历史影像（可离线）':'OpenStreetMap 街道底图（需联网）';
}
$('baseMode').onchange=updateBase;
$('showHistory').onchange=updateBase;
showMesh.onchange=()=>panels.forEach(p=>p.mesh.setVisible(showMesh.checked));
const drag=new DragBox({condition:e=>drawing&&e.originalEvent.button===0});
left.map.addInteraction(drag);
function arm(value){drawing=value;$('box').setAttribute('aria-pressed',value);$('map').classList.toggle('drawing',value);}
drag.on('boxend',()=>{
  box=drag.getGeometry().getExtent().slice();selected=null;arm(false);selection.clear();selection.addFeature(new Feature(fromExtent(box)));render();
});
function clearBox(){box=null;selection.clear();arm(false);selected=null;render();}
function select(id,pan){
  selected=id;
  if(pan)worldView.animate({center:indexed.get(id).center,duration:230});
  render();
}
function fit(){
  const extent=source.getExtent();
  if(indexed.size)worldView.fit(extent,{size:left.map.getSize(),padding:[42,28,42,28],maxZoom:15});
}
function setCompare(on){
  analysisMode=false;futureMode=false;timelineMode=false;$('timelinePane').hidden=true;$('analysisPane').hidden=true;$('futurePane').hidden=true;$('rankPane').hidden=false;
  $('analysisBtn').setAttribute('aria-pressed',false);$('futureBtn').setAttribute('aria-pressed',false);
  $('leftTag').textContent='预测热点';$('period').textContent=(data.cutoff+1)+' — '+(data.cutoff+5);$('credit').textContent=historicalCredit;
  panels.forEach(p=>p.marks.setOpacity(.75));
  document.querySelector('.maplegend').hidden=false;
  reveal=on;$('right').hidden=!on;$('maps').classList.toggle('paired',on);
  $('prediction').setAttribute('aria-pressed',!on);$('comparison').setAttribute('aria-pressed',on);
  $('sort').hidden=!on;if(!on)$('sort').value='pred';
  panels.forEach(p=>p.map.updateSize());
  render();if(!selected&&!box)fit();
}
function showAnalysis(){
  if(!analysis)return;
  analysisMode=true;futureMode=false;timelineMode=false;$('timelinePane').hidden=true;reveal=false;selected=null;
  $('analysisPane').hidden=false;$('futurePane').hidden=true;$('rankPane').hidden=true;$('right').hidden=true;$('maps').classList.remove('paired');
  $('leftTag').textContent='历史预测误差';$('period').textContent=(data.cutoff+1)+' — '+(data.cutoff+5);$('credit').textContent=historicalCredit;
  document.querySelector('.maplegend').hidden=true;
  panels.forEach(p=>p.marks.setOpacity(Number($('gridOpacity').value)/100));
  $('prediction').setAttribute('aria-pressed',false);$('comparison').setAttribute('aria-pressed',false);$('analysisBtn').setAttribute('aria-pressed',true);$('futureBtn').setAttribute('aria-pressed',false);
  panels.forEach(p=>p.map.updateSize());render();fit();
}
function showFuture(){
  if(!futureData)return;
  futureMode=true;analysisMode=false;timelineMode=false;$('timelinePane').hidden=true;reveal=false;selected=null;box=null;selection.clear();arm(false);
  $('futurePane').hidden=false;$('analysisPane').hidden=true;$('rankPane').hidden=true;$('right').hidden=true;$('maps').classList.remove('paired');
  $('prediction').setAttribute('aria-pressed',false);$('comparison').setAttribute('aria-pressed',false);
  $('analysisBtn').setAttribute('aria-pressed',false);$('futureBtn').setAttribute('aria-pressed',true);
  $('leftTag').textContent='2026—2028 增长情景';$('period').textContent='2026 — 2028';
  $('credit').textContent='建成区时序 © DLR · WSF Tracker · CC BY 4.0｜2026 基期';
  document.querySelector('.maplegend').hidden=true;
  panels.forEach(p=>{p.marks.setOpacity(.58);p.map.updateSize();});
  render();fit();
}
function showTimeline(segment,year){
  if(!timelineData||data!==originalData)return;
  timelineSegment=segment;timelineYear=year;timelineMode=true;futureMode=false;analysisMode=false;reveal=false;selected=null;box=null;selection.clear();arm(false);
  for(const id of ['evolutionYear','trackerYear'])$(id).parentElement.classList.toggle('active',id===(segment==='evolution'?'evolutionYear':'trackerYear'));
  $('timelinePane').hidden=false;$('rankPane').hidden=true;$('analysisPane').hidden=true;$('futurePane').hidden=true;$('right').hidden=true;$('maps').classList.remove('paired');
  for(const id of ['prediction','comparison','analysisBtn','futureBtn'])$(id).setAttribute('aria-pressed',false);
  const label=segment==='evolution'?'WSF Evolution':'WSF Tracker';
  $('period').textContent=year===2026?'2026-01':year===2016?'2016-07':String(year);
  $('leftTag').textContent=year===2016?'2016 年起点覆盖':`${year} 年观测新增`;$('credit').textContent=`年度建成区观测 © DLR · ${label} · CC BY 4.0`;
  document.querySelector('.maplegend').hidden=true;
  panels.forEach(p=>{p.marks.setOpacity(.6);p.map.updateSize();});
  render();fit();
}
function renderTimeline(){
  if(!timelineMode)return;
  const rows=inRange.map(r=>({id:r.id,...timelineValue(r.id)})).filter(r=>r.cover!==null);
  const label=timelineSegment==='evolution'?'WSF Evolution':'WSF Tracker';
  $('timelineTitle').textContent=`${timelineYear} 年建成区观测`;
  $('timelineIntro').textContent=`${label} · 与同一产品上一年比较。${timelineYear===2026?'2026 年仅截至 1 月。':''}${timelineYear===2016?'2016 年为该产品起点，不作同比。':''}`;
  const baseline=timelineYear===2016;
  $('timelineStats').textContent=`当前范围 ${rows.length} 格 · ${baseline?'起点覆盖':'年度新增'} ${rows.reduce((sum,r)=>sum+r.gain,0).toFixed(2)} km²`;
  $('timelineTopList').previousElementSibling.textContent=baseline?'覆盖率最高的网格':'年度新增较多的网格';
  $('timelineTopList').replaceChildren(...rows.sort((a,b)=>b.gain-a.gain).slice(0,10).map(r=>{
    const li=document.createElement('li'),button=document.createElement('button');
    button.textContent=`${r.id} · ${baseline?'覆盖':'新增'} ${r.gain.toFixed(3)} km²`;button.onclick=()=>select(r.id,true);li.append(button);return li;
  }));
  const item=selected?timelineValue(selected):null;
  $('timelineSelected').textContent=item?`网格 ${selected} · ${timelineYear} 年建成占比 ${(item.cover*100).toFixed(1)}%${baseline?' · 产品起点':` · 较上一年新增 ${item.gain.toFixed(3)} km²`}`:'点击地图或名单中的网格查看年度观测。';
}
function renderAnalysis(){
  if(!analysisMode||!analysis)return;
  const model=$('analysisModel').value, chosen=inRange.map(r=>analysis[r.id]).filter(Boolean);
  $('analysisScale').classList.toggle('diverging',$('metric').value==='error');
  $('analysisScale').firstElementChild.textContent=$('metric').value==='error'?'低估':'低值';
  $('analysisScale').lastElementChild.textContent=$('metric').value==='error'?'高估':'高值';
  const total=key=>chosen.reduce((sum,item)=>sum+item[key],0);
  const pred=chosen.reduce((sum,item)=>sum+item.pred[model],0),obs=total('obs');
  const mae=chosen.length?chosen.reduce((sum,item)=>sum+Math.abs(item.pred[model]-item.obs),0)/chosen.length:0;
  const cover=chosen.length?chosen.reduce((sum,item)=>sum+item.history[3][1],0)/chosen.length:0;
  $('analysisStats').innerHTML=`<div><span>选中网格</span><b>${chosen.length}</b></div><div><span>2010 平均覆盖率</span><b>${(cover*100).toFixed(1)}%</b></div><div><span>预测 / 观测新增</span><b>${pred.toFixed(2)} / ${obs.toFixed(2)} km²</b></div><div><span>平均绝对误差</span><b>${mae.toFixed(4)} km²/格</b></div>`;
  const minObserved=Math.max(0,Number($('minObserved').value)||0),minMiss=Math.max(0,Number($('minMiss').value)||0);
  reviewRows=inRange.map(r=>({id:r.id,item:analysis[r.id]})).filter(r=>r.item&&r.item.obs>=minObserved&&r.item.obs-r.item.pred[model]>=minMiss)
    .sort((a,b)=>(b.item.obs-b.item.pred[model])-(a.item.obs-a.item.pred[model])||a.id.localeCompare(b.id));
  $('reviewCount').textContent=`符合条件 ${reviewRows.length} 格 · 显示前 10 格`;
  $('exportReview').disabled=!reviewRows.length;
  $('reviewList').replaceChildren(...reviewRows.slice(0,10).map(({id,item})=>{
    const li=document.createElement('li'),button=document.createElement('button');
    const name=document.createElement('span'),miss=document.createElement('b');
    name.textContent=id+' · 实际 '+item.obs.toFixed(3);miss.textContent='低估 '+(item.obs-item.pred[model]).toFixed(3);
    button.append(name,miss);button.onclick=()=>select(id,true);li.append(button);return li;
  }));
  const item=analysis[selected];
  if(!item){$('gridHistory').textContent='点击地图上的网格查看历史曲线。';return;}
  const points=item.history.map(([,cover],i)=>`${20+i*90},${112-cover*100}`).join(' ');
  const labels=item.history.map(([year,cover])=>`<span>${year}<b>${(cover*100).toFixed(1)}%</b></span>`).join('');
  $('gridHistory').innerHTML=`<h3>网格 ${selected}</h3><p>已识别聚居地占整格比例</p><svg viewBox="0 0 310 125" role="img" aria-label="1995 至 2010 年聚居地占比变化"><path d="M20 112H290" stroke="#b8c9c1"/><polyline points="${points}" fill="none" stroke="#22745c" stroke-width="3"/>${item.history.map(([,cover],i)=>`<circle cx="${20+i*90}" cy="${112-cover*100}" r="4" fill="#22745c"/>`).join('')}</svg><div class="historyLabels">${labels}</div><p>本格预测 ${item.pred[model].toFixed(4)} km² · 观测 ${item.obs.toFixed(4)} km² · 误差 ${(item.pred[model]-item.obs).toFixed(4)} km²</p>`;
}
function renderCandidates(){
  $('exportCandidates').disabled=!candidateData;
  if(!candidateData){$('candidateList').replaceChildren();return;}
  const commercial=$('candidateMode').value==='commercial';
  $('candidateList').replaceChildren(...candidateData.candidates.map(row=>{
    const li=document.createElement('li'),button=document.createElement('button'),title=document.createElement('b'),detail=document.createElement('span'),inspect=document.createElement('button');
    const poi=candidatePoi.get(row.id);
    title.textContent=`#${row.rank} · 网格 ${row.id}`;
    detail.textContent=`预计新增 ${row.pred_km2.toFixed(3)} km² · 2026 建成占比 ${(row.cover_2026*100).toFixed(1)}%`;
    button.append(title,detail);button.onclick=()=>select(row.id,true);li.append(button);
    const evidence=document.createElement('span');evidence.className='candidateEvidence';
    evidence.textContent=poi?(commercial?`现状美食 ${poi.counts['美食']}、购物 ${poi.counts['购物']} 条`:`现状学校 ${poi.counts['学校']}、医院 ${poi.counts['医院']} 条`):'尚未核查现状 POI';
    inspect.textContent=poi?'重新查询本格 POI':'查询本格现状 POI';inspect.className='candidateInspect';
    inspect.onclick=async()=>{
      inspect.disabled=true;inspect.textContent='查询中…';
      try{const result=await fetchJson(`/api/future-poi?id=${encodeURIComponent(row.id)}`);candidatePoi.set(row.id,result);$('candidateMsg').textContent=`网格 ${row.id} 现状 POI 查询于 ${result.retrieved_at}；结果为检索匹配数。`;renderFuture();}
      catch(error){$('candidateMsg').textContent=error.message;inspect.disabled=false;inspect.textContent='重试本格 POI 查询';}
    };
    li.append(evidence,inspect);return li;
  }));
}
function renderFuture(){
  if(!futureMode||!futureData)return;
  const metrics=futureData.validation;
  $('futureValidation').replaceChildren(...[
    ['留出验证 MAE',`${metrics.mae_km2} km²/格`],['前 20 热点命中',`${metrics.top20_hits} / 20`],
    ['简单趋势基线 MAE',`${metrics.baseline_mae_km2} km²/格`],['预测年份','2026—2028']
  ].map(([label,value])=>{const div=document.createElement('div'),name=document.createElement('span'),number=document.createElement('b');name.textContent=label;number.textContent=value;div.append(name,number);return div;}));
  $('futureTopList').replaceChildren(...futureData.rows.slice(0,10).map(row=>{
    const li=document.createElement('li'),button=document.createElement('button'),name=document.createElement('b'),value=document.createElement('span');
    name.textContent=`#${row.rank} · 网格 ${row.id}`;value.textContent=`预计新增 ${row.pred_km2.toFixed(3)} km²`;
    button.append(name,value);button.onclick=()=>select(row.id,true);li.append(button);return li;
  }));
  const row=futureIndex.get(selected),poi=candidatePoi.get(selected);
  $('futureSelected').textContent=row?`网格 ${row.id}｜2026 年已建成占比 ${(row.cover_2026*100).toFixed(1)}%｜预计 2026—2028 年新增 ${row.pred_km2.toFixed(3)} km²${poi?`｜1.5 公里现状美食 ${poi.counts['美食']}、购物 ${poi.counts['购物']}、学校 ${poi.counts['学校']}、医院 ${poi.counts['医院']} 条`:''}`:
    '点击地图或名单中的网格查看预测。';
  renderCandidates();
}
function cell(tr,text){tr.insertCell().textContent=text;}
function render(){
  if(!data)return;
  count=Number($('limit').value);
  const sort=$('sort').value;
  inRange=[...indexed.values()].filter(r=>!box||containsCoordinate(box,r.center));
  shown=inRange.filter(r=>r[sort]<=count).sort((a,b)=>a[sort]-b[sort]);
  const predicted=inRange.filter(r=>r.pred<=count);
  $('scopeLabel').textContent=box?'选区网格':'全区网格';
  $('count').textContent=inRange.length.toLocaleString('en-US');
  $('statLabel').textContent=reveal?'两榜重合':'预测热点';
  $('stat').textContent=reveal?predicted.filter(r=>r.actual<=count).length:predicted.length;
  $('clear').hidden=!box;$('lasthead').textContent=reveal?'观测':'初筛';
  $('rows').replaceChildren(...shown.map(r=>{
    const tr=document.createElement('tr');tr.tabIndex=0;tr.setAttribute('aria-selected',r.id===selected);
    cell(tr,r.pred);cell(tr,r.id);cell(tr,reveal?r.actual:r.candidate);
    tr.dataset.id=r.id;
    tr.onclick=()=>select(r.id,true);
    tr.onkeydown=e=>{
      if(e.key==='Enter'||e.key===' '){
        e.preventDefault();select(r.id,true);
        document.querySelector('#rows tr[aria-selected="true"]')?.focus({preventScroll:true});
      }else if(['ArrowUp','ArrowDown','Home','End'].includes(e.key)){
        e.preventDefault();
        const dest={ArrowUp:tr.previousElementSibling,ArrowDown:tr.nextElementSibling,Home:tr.parentElement.firstElementChild,End:tr.parentElement.lastElementChild}[e.key];
        dest?.focus();
      }
    };return tr;
  }));
  $('empty').hidden=shown.length>0;
  observedSum.hidden=!reveal;
  if(reveal)sum.textContent=inRange.reduce((total,r)=>total+r.obs,0).toFixed(3);
  const r=indexed.get(selected);
  $('selected').hidden=!r;
  if(r)$('selected').textContent=r.id+'　预测 #'+r.pred+(reveal?'　观测 #'+r.actual+'　新增 '+r.obs.toFixed(3)+' km²':'');
  $('inspectSelected').disabled=!analysis||!r;
  $('scope').textContent=box?'当前范围 · 框选':'当前范围 · 全区';
  panels.forEach(p=>p.marks.changed());
  renderAnalysis();
  renderFuture();
  renderTimeline();
}
function activate(payload){
  const features=format.readFeatures(payload.grid,projection);
  const rows=new globalThis.Map(payload.rows.map(r=>[r.id,r]));
  if(!rows.size||rows.size!==features.length||features.some(f=>!rows.has(f.get('grid_id'))))throw Error('网格与模型结果不一致');
  resetOverlays();
  source.clear();indexed.clear();selection.clear();box=null;selected=null;arm(false);
  facilitySource.clear();facilityChecks.length=0;renderFacilityComparison();
  candidateData=null;candidatePoi.clear();futureIndex.clear();futureStyles.clear();$('candidateMsg').textContent='';
  for(const f of features){
    const r=rows.get(f.get('grid_id'));indexed.set(r.id,{...r,center:getCenter(f.getGeometry().getExtent())});
  }
  source.addFeatures(features);data=payload;analysis=payload===originalData?originalAnalysis:null;
  futureData=payload===originalData?originalFuture:null;
  if(futureData){for(const row of futureData.rows)futureIndex.set(row.id,row);}
  $('analysisBtn').hidden=!analysis;
  $('futureBtn').hidden=!futureData;
  $('timelineBar').hidden=!timelineData||payload!==originalData;
  $('explore').hidden=!analysis;$('facilities').hidden=!analysis;
  panels.forEach(p=>{p.places.setVisible(Boolean(analysis));p.facilities.setVisible(Boolean(analysis));});
  $('region').textContent=payload.name;$('period').textContent=(payload.cutoff+1)+' — '+(payload.cutoff+5);
  $('comparison').hidden=payload.rows[0].actual===null;
  const bounds=transformExtent(source.getExtent(),'EPSG:3857','EPSG:4326');
  const backdrop=basemaps.find(b=>b.year<=payload.cutoff && containsExtent(b.extent,bounds));
  const image=backdrop?new ImageStatic({url:backdrop.url,projection:'EPSG:4326',imageExtent:backdrop.extent}):null;
  for(const panel of panels){
    panel.bottom.setSource(image);
    panel.mesh.setVisible(false);
  }
  $('showMesh').checked=false;
  $('baseControls').hidden=!image;
  $('baseMode').querySelector('[value="local"]').disabled=!image;
  $('showHistory').disabled=!image;
  $('baseMode').value='street';$('showHistory').checked=false;updateBase();
  historicalCredit=backdrop?'聚居地底图（截至 '+backdrop.year+' 年） © DLR · WSF Evolution · CC BY 4.0':'区域数据 · '+payload.name;
  $('credit').textContent=historicalCredit;
  $('limit').value='10';setCompare(false);fit();
}
$('limit').onchange=()=>{selected=null;render();};
$('sort').onchange=()=>{selected=null;render();};
$('prediction').onclick=()=>setCompare(false);$('comparison').onclick=()=>setCompare(true);
$('analysisBtn').onclick=showAnalysis;
$('futureBtn').onclick=showFuture;
for(const [segment,id,valueId] of [['evolution','evolutionYear','evolutionValue'],['tracker','trackerYear','trackerValue']]){
  $(id).oninput=()=>{const year=Number($(id).value);$(valueId).textContent=year===2026?'2026-01':String(year);showTimeline(segment,year);};
}
$('metric').onchange=()=>{fillCache.clear();render();};
$('analysisModel').onchange=()=>{fillCache.clear();render();if($('facilityDlg').open)populateFacilityGrid();};
$('gridOpacity').oninput=()=>{$('gridOpacityValue').textContent=$('gridOpacity').value+'%';if(analysisMode)panels.forEach(p=>p.marks.setOpacity(Number($('gridOpacity').value)/100));};
for(const id of ['minObserved','minMiss'])$(id).oninput=render;
$('exportReview').onclick=()=>{
  if(!reviewRows.length)return;
  const model=$('analysisModel').value;
  const lines=['grid_id,model,pred_km2,obs_km2,underestimate_km2',...reviewRows.map(({id,item})=>[id,model,item.pred[model],item.obs,(item.obs-item.pred[model]).toFixed(6)].join(','))];
  const url=URL.createObjectURL(new Blob(['\uFEFF',lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));
  const link=document.createElement('a');link.href=url;link.download='武汉-漏报增长网格核查.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),500);
};
$('box').onclick=()=>arm(!drawing);$('clear').onclick=clearBox;$('fit').onclick=()=>{clearBox();fit();};
$('plus').onclick=()=>worldView.animate({zoom:worldView.getZoom()+1,duration:180});
$('minus').onclick=()=>worldView.animate({zoom:worldView.getZoom()-1,duration:180});
$('export').onclick=()=>{
  const keys=reveal?['id','pred','candidate','actual','obs']:['id','pred','candidate'];
  const labels=reveal?'grid_id,hotspot_rank,candidate_rank,observed_rank,obs_km2':'grid_id,hotspot_rank,candidate_rank';
  const csv=[labels,...shown.map(r=>keys.map(k=>r[k]).join(','))].join('\r\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));a.download=data.name+'-热点排名.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),500);
};
$('connect').onclick=()=>$('dataDlg').showModal();
let placePage=0;
async function loadPlaces(append=false){
  const category=$('placeCategory').value;
  if(!append){placePage=0;placeSource.clear();$('placeResults').replaceChildren();}
  $('searchPlaces').disabled=true;$('morePlaces').disabled=true;$('placeMsg').textContent='正在查询地点…';
  try{
    const result=await fetchJson('/api/places?'+new URLSearchParams({category,page:String(placePage)}));
    for(const place of result.places){
      const feature=new Feature(new Point(fromLonLat([place.lon,place.lat])));feature.set('place',place);placeSource.addFeature(feature);
      const button=document.createElement('button'),name=document.createElement('b'),address=document.createElement('span');
      name.textContent=place.name;address.textContent=place.address||'暂无地址';button.append(name,address);
      button.onclick=()=>{worldView.animate({center:fromLonLat([place.lon,place.lat]),zoom:15,duration:350});$('exploreDlg').close();};
      $('placeResults').append(button);
    }
    $('placeMsg').textContent=`${category} · 本次显示 ${$('placeResults').childElementCount} 条；检索结果仅供参考`;
    $('morePlaces').hidden=result.places.length<20||placePage>=3;
  }catch(error){$('placeMsg').textContent=error.message;$('morePlaces').hidden=true;}
  finally{$('searchPlaces').disabled=false;$('morePlaces').disabled=false;}
}
$('explore').onclick=()=>{$('exploreDlg').showModal();if(!$('placeResults').childElementCount)loadPlaces();};
$('searchPlaces').onclick=()=>loadPlaces();
$('placeCategory').onchange=()=>loadPlaces();
$('morePlaces').onclick=()=>{placePage++;loadPlaces(true);};
$('compareAreas').onclick=async()=>{
  $('compareAreas').disabled=true;$('activityMsg').textContent='正在比较商圈…';$('activityResults').replaceChildren();
  try{
    const result=await fetchJson('/api/activity');
    for(const area of result.areas){
      const button=document.createElement('button'),name=document.createElement('b'),count=document.createElement('span');
      name.textContent=area.name;count.textContent=`周边 1 公里美食地点检索匹配 ${area.food_results} 条`;
      button.append(name,count);button.onclick=()=>{worldView.animate({center:fromLonLat([area.lon,area.lat]),zoom:14,duration:350});$('exploreDlg').close();};
      $('activityResults').append(button);
    }
    $('activityMsg').textContent=`数据检索时间：${result.retrieved_at}`;
  }catch(error){$('activityMsg').textContent=error.message;}
  finally{$('compareAreas').disabled=false;}
};
const facilityChecks=[];
function updateFacilityGrid(){
  const id=$('facilityGrid').value,item=analysis?.[id],row=indexed.get(id);
  if(!item||!row)return;
  const model=$('analysisModel').value,[lon,lat]=toLonLat(row.center);
  $('facilityForecast').textContent=`网格 ${id}｜首页热点预测排名 #${row.pred}｜${$('analysisModel').selectedOptions[0].text}预测新增 ${item.pred[model].toFixed(3)} km²｜实际新增 ${item.obs.toFixed(3)} km²｜2010 年聚居地占比 ${(item.history[3][1]*100).toFixed(1)}%`;
  $('facilityCenter').textContent=`查询网格中心：${lon.toFixed(5)}°E，${lat.toFixed(5)}°N`;
  $('facilityResults').replaceChildren();$('facilityMsg').textContent='';facilitySource.clear();
  select(id,true);
}
function populateFacilityGrid(){
  if(!analysis)return;
  const model=$('analysisModel').value,previous=selected||$('facilityGrid').value;
  const topIds=[...indexed.values()].sort((a,b)=>a.pred-b.pred).slice(0,20).map(row=>row.id);
  const ids=topIds.slice();
  if(previous&&analysis[previous]&&!ids.includes(previous))ids.unshift(previous);
  $('facilityGrid').replaceChildren(...ids.map((id,i)=>{
    const option=document.createElement('option');option.value=id;
    option.textContent=`热点 #${indexed.get(id).pred} · ${id}${topIds.includes(id)?'':'（当前选中）'}`;
    return option;
  }));
  $('facilityGrid').value=previous&&analysis[previous]?previous:ids[0];
  updateFacilityGrid();
}
function openFacilityGrid(){
  if(!analysis)return;
  $('facilityDlg').showModal();populateFacilityGrid();
}
$('facilities').onclick=openFacilityGrid;
$('inspectSelected').onclick=openFacilityGrid;
$('facilityGrid').onchange=updateFacilityGrid;
function renderFacilityComparison(){
  $('exportFacilities').disabled=!facilityChecks.length;
  $('facilityComparison').replaceChildren(...facilityChecks.map(record=>{
    const button=document.createElement('button'),name=document.createElement('b'),counts=document.createElement('span');
    name.textContent=`热点 #${record.hotspotRank} · ${record.id} · 预测 ${record.pred.toFixed(3)} / 实际 ${record.obs.toFixed(3)} km²`;
    counts.textContent=`${record.radius/1000} 公里：学校 ${record.counts['学校']}、医院 ${record.counts['医院']}、公园 ${record.counts['公园']}`;
    button.append(name,counts);button.onclick=()=>{
      $('analysisModel').value=record.model;select(record.id,true);populateFacilityGrid();
    };return button;
  }));
}
$('checkFacilities').onclick=async()=>{
  const id=$('facilityGrid').value,row=indexed.get(id),item=analysis?.[id];
  if(!row||!item)return;
  const model=$('analysisModel').value,[lon,lat]=toLonLat(row.center),radius=Number($('facilityRadius').value);
  $('checkFacilities').disabled=true;$('facilityMsg').textContent='正在检索周边设施…';
  $('facilityResults').replaceChildren();facilitySource.clear();
  try{
    const result=await fetchJson('/api/facilities?'+new URLSearchParams({lon:String(lon),lat:String(lat),radius:String(radius)}));
    facilitySource.addFeature(new Feature(new CircleGeometry(fromLonLat([lon,lat]),radius)));
    for(const group of result.groups){
      const section=document.createElement('section'),heading=document.createElement('h3'),list=document.createElement('div');
      heading.textContent=`${group.category} · 检索到 ${group.returned} 条${group.returned===20?'（仅显示前 20 条）':''}`;
      list.className='facilityList';
      for(const place of group.places){
        const button=document.createElement('button'),name=document.createElement('b'),address=document.createElement('span');
        name.textContent=place.name;address.textContent=place.address||'暂无地址';button.append(name,address);
        button.onclick=()=>{worldView.animate({center:fromLonLat([place.lon,place.lat]),zoom:15,duration:350});$('facilityDlg').close();};
        list.append(button);
      }
      section.append(heading,list);$('facilityResults').append(section);
    }
    const counts=Object.fromEntries(result.groups.map(group=>[group.category,group.returned]));
    const record={id,model,hotspotRank:row.pred,pred:item.pred[model],obs:item.obs,radius,counts,retrievedAt:result.retrieved_at};
    const key=entry=>`${entry.id}:${entry.model}:${entry.radius}`;
    const old=facilityChecks.findIndex(entry=>key(entry)===key(record));
    if(old>=0)facilityChecks.splice(old,1);
    facilityChecks.unshift(record);renderFacilityComparison();
    $('facilityMsg').textContent=`网格 ${id} 已核查 ${radius/1000} 公里范围 · ${result.retrieved_at} · 结果为检索样本`;
  }catch(error){$('facilityMsg').textContent=error.message;}
  finally{$('checkFacilities').disabled=false;}
};
$('exportFacilities').onclick=()=>{
  if(!facilityChecks.length)return;
  const lines=['grid_id,hotspot_rank,analysis_model,pred_2011_2015_km2,observed_2011_2015_km2,radius_m,school_returned,hospital_returned,park_returned,poi_retrieved_at',
    ...facilityChecks.map(r=>[r.id,r.hotspotRank,r.model,r.pred.toFixed(6),r.obs.toFixed(6),r.radius,r.counts['学校'],r.counts['医院'],r.counts['公园'],r.retrievedAt].join(','))];
  const url=URL.createObjectURL(new Blob(['\uFEFF',lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));
  const link=document.createElement('a');link.href=url;link.download='武汉-增长网格与现状设施核查.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),500);
};
$('candidateMode').onchange=renderCandidates;
$('generateCandidates').onclick=async()=>{
  $('generateCandidates').disabled=true;$('candidateMsg').textContent='正在筛选相互分散的高增长网格…';
  try{
    candidateData=await fetchJson('/api/future-opportunities');
    $('candidateMsg').textContent=`筛出 ${candidateData.candidates.length} 个调查区。点击单格查询现状 POI；查询次数受百度 AK 配额限制。`;
    renderFuture();
  }catch(error){$('candidateMsg').textContent=error.message;}
  finally{$('generateCandidates').disabled=false;}
};
$('exportCandidates').onclick=()=>{
  if(!candidateData)return;
  const lines=['grid_id,growth_rank,pred_2026_2028_km2,cover_2026,recent_growth_km2,food_matches,shopping_matches,school_matches,hospital_matches,poi_retrieved_at',
    ...candidateData.candidates.map(row=>{const poi=candidatePoi.get(row.id);return [row.id,row.rank,row.pred_km2,row.cover_2026,row.recent_growth_km2,poi?.counts['美食']??'',poi?.counts['购物']??'',poi?.counts['学校']??'',poi?.counts['医院']??'',poi?.retrieved_at??''].join(',');})];
  const url=URL.createObjectURL(new Blob(['\uFEFF',lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));
  const link=document.createElement('a');link.href=url;link.download='武汉-未来增长与配套候选区.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),500);
};
document.querySelectorAll('.close').forEach(b=>b.onclick=()=>b.closest('dialog').close());
let originalData,originalAnalysis,originalFuture;
$('restore').onclick=()=>{activate(originalData);$('runMsg').textContent='';$('dataDlg').close();};
$('run').onclick=async()=>{
  const file=$('bundle').files[0];
  if(!file){$('runMsg').textContent='请选择 ZIP 数据包';return;}
  $('run').disabled=true;$('restore').disabled=true;$('runMsg').textContent='正在训练模型并计算全区排名…';
  try{
    const result=await fetchJson('/api/forecast',{method:'POST',headers:{'Content-Type':'application/zip'},body:file});
    activate(result);$('dataDlg').close();$('runMsg').textContent='计算完成';
  }catch(e){$('runMsg').textContent=e.message;}finally{$('run').disabled=false;$('restore').disabled=false;}
};
try{
  const [result,analytics,future,timelines]=await Promise.all([fetchJson('./wuhan.json'),fetchJson('./wuhan-analysis.json'),fetchJson('./wuhan-future.json').catch(()=>null),fetchJson('./wuhan-timelines.json').catch(()=>null)]);
  originalData=result;originalAnalysis=analytics;originalFuture=future;timelineData=timelines;activate(originalData);
}catch(e){$('error').textContent=e.message;$('error').hidden=false;}
try{
  const health=await fetchJson('/api/health');
  if(!health.ak_configured){
    $('placeMsg').textContent='未配置百度地图 AK：请在 web/.env.local 写入 BAIDU_MAP_AK=你的密钥。';
    $('facilityMsg').textContent='未配置百度地图 AK：请在 web/.env.local 写入 BAIDU_MAP_AK=你的密钥。';
  }
  if(!health.forecast_available){
    $('run').disabled=true;
    $('runMsg').textContent='区域预测依赖尚未安装。需要上传 ZIP 时请运行 web/start-full.cmd。';
  }
}catch(error){
  for(const id of ['explore','facilities','run'])$(id).disabled=true;
  $('error').textContent=error.message;$('error').hidden=false;
}



