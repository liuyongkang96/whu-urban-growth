import GeoJSON from 'ol/format/GeoJSON.js';
import VectorLayer from 'ol/layer/Vector.js';
import VectorSource from 'ol/source/Vector.js';
import ImageLayer from 'ol/layer/Image.js';
import ImageWMS from 'ol/source/ImageWMS.js';
import {Style,Fill,Stroke,Circle} from 'ol/style.js';

const $=id=>document.getElementById(id);
const geoStyle=new Style({stroke:new Stroke({color:'#465ab1',width:2}),fill:new Fill({color:'#566bb415'}),image:new Circle({radius:5,fill:new Fill({color:'#5263a2'}),stroke:new Stroke({color:'#fff',width:1})})});
export function setupLayers(panels){
  const entries=new Set();
  let revision=0;
  function attach(title,make){
    const pair=panels.map(p=>{const l=make();l.setOpacity(.75);p.map.getLayers().insertAt(3,l);return l;});
    const line=document.createElement('div');line.className='layerrow';
    const name=document.createElement('span');name.textContent=title;
    const remove=document.createElement('button');remove.textContent='移除';
    const slider=document.createElement('input');slider.type='range';slider.min=0;slider.max=100;slider.value=75;slider.setAttribute('aria-label',title+' 不透明度');
    slider.oninput=()=>pair.forEach(l=>l.setOpacity(slider.value/100));
    const entry={remove:()=>{panels.forEach((p,i)=>p.map.removeLayer(pair[i]));line.remove();entries.delete(entry);}};
    remove.onclick=entry.remove;entries.add(entry);line.append(name,remove,slider);$('layerlist').append(line);
  }
  $('layers').onclick=()=>$('layerDlg').showModal();
  $('baseOpacity').oninput=()=>panels.forEach(p=>p.bottom.setOpacity($('baseOpacity').value/100));
  $('sourceType').onchange=()=>{
    $('geoInput').hidden=$('sourceType').value!=='file';$('wmsInputs').hidden=$('sourceType').value!=='wms';$('layerMsg').textContent='';
  };
  $('geo').onchange=async()=>{
    const file=$('geo').files[0];if(!file)return;
    try{
      const doc=JSON.parse(await file.text());
      const features=new GeoJSON().readFeatures(doc,{dataProjection:'EPSG:4326',featureProjection:'EPSG:3857'});
      if(!features.length||features.some(f=>!f.getGeometry()||!f.getGeometry().getExtent().every(Number.isFinite)))throw Error('文件需要有效的 WGS84 要素');
      const source=new VectorSource({features});
      attach(file.name,()=>new VectorLayer({source,style:geoStyle}));$('layerMsg').textContent='已添加 '+features.length+' 个要素';
    }catch(e){$('layerMsg').textContent=e.message;}finally{$('geo').value='';}
  };
  $('addWms').onclick=async()=>{
    const version=revision;
    $('addWms').disabled=true;
    try{
      const url=new URL($('url').value,location.href),layer=$('layerName').value.trim();
      if(!['http:','https:'].includes(url.protocol)||!$('url').value.trim()||!layer)throw Error('请填写服务地址与图层名称');
      const bbox=panels[0].map.getView().calculateExtent(panels[0].map.getSize());
      const probe=new URL(url);
      for(const [k,v] of Object.entries({SERVICE:'WMS',VERSION:'1.1.1',REQUEST:'GetMap',LAYERS:layer,STYLES:'',SRS:'EPSG:3857',BBOX:bbox.join(','),WIDTH:128,HEIGHT:128,FORMAT:'image/png',TRANSPARENT:'TRUE'}))probe.searchParams.set(k,v);
      $('layerMsg').textContent='正在检查 GetMap…';
      await new Promise((ok,fail)=>{
        const img=new Image();const timer=setTimeout(()=>fail(Error('WMS 请求超时')),12000);
        img.onload=()=>{clearTimeout(timer);ok();};img.onerror=()=>{clearTimeout(timer);fail(Error('GetMap 未返回可显示的图片，请检查图层名、地址和坐标系'));};img.src=probe.href;
      });
      if(version!==revision)return;
      const source=new ImageWMS({url:url.href,params:{LAYERS:layer,VERSION:'1.1.1',FORMAT:'image/png',TRANSPARENT:true},ratio:1});
      attach(layer,()=>new ImageLayer({source}));$('layerMsg').textContent='已连接 '+layer;
    }catch(e){$('layerMsg').textContent=e.message;}finally{$('addWms').disabled=false;}
  };
  return ()=>{revision++;for(const e of [...entries])e.remove();$('baseOpacity').value=55;panels.forEach(p=>p.bottom.setOpacity(.55));$('layerMsg').textContent='';};
}


