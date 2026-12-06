export async function fetchJson(url,options){
  let response;
  try{response=await fetch(url,options);}catch{
    throw Error('无法连接网站服务。请运行 web/start.cmd 并等待命令窗口显示 Ready。');
  }
  const contentType=response.headers.get('content-type')||'';
  if(!contentType.toLowerCase().includes('application/json')){
    throw Error(url.startsWith('/api/')?'当前打开的是静态预览，缺少 Python 接口。请关闭预览并运行 web/start.cmd。':'数据文件返回了网页，请重新运行 web/start.cmd 构建页面。');
  }
  let result;
  try{result=await response.json();}catch{
    throw Error('接口返回的 JSON 无效，请检查启动窗口中的报错。');
  }
  if(!response.ok)throw Error(result?.error||`接口请求失败（HTTP ${response.status}）`);
  return result;
}
