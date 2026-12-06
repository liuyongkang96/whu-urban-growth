import test from 'node:test';
import assert from 'node:assert/strict';
import {fetchJson} from '../src/api.js';

test('HTML fallback from a static preview gives a usable API error',async()=>{
  const original=globalThis.fetch;
  globalThis.fetch=async()=>new Response('<!doctype html>',{headers:{'content-type':'text/html'}});
  try{
    await assert.rejects(fetchJson('/api/places'),/静态预览.*web\/start\.cmd/);
  }finally{globalThis.fetch=original;}
});

test('JSON API errors keep the server explanation',async()=>{
  const original=globalThis.fetch;
  globalThis.fetch=async()=>new Response(JSON.stringify({error:'未配置百度地图 AK'}),
    {status:503,headers:{'content-type':'application/json; charset=utf-8'}});
  try{
    await assert.rejects(fetchJson('/api/places'),/未配置百度地图 AK/);
  }finally{globalThis.fetch=original;}
});

test('valid JSON is returned without changing its values',async()=>{
  const original=globalThis.fetch;
  globalThis.fetch=async()=>new Response(JSON.stringify({places:[{name:'测试'}]}),
    {headers:{'content-type':'application/json'}});
  try{
    assert.deepEqual(await fetchJson('/api/places'),{places:[{name:'测试'}]});
  }finally{globalThis.fetch=original;}
});
