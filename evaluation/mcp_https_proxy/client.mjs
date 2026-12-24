/* Official MCP v2 client. Parent supplies only an ephemeral fixture bearer and
   NODE_EXTRA_CA_CERTS scoped to this child. No other endpoint is accepted. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';

const require = createRequire(new URL('../mcp_host_compat/package.json',import.meta.url));
const {Client,StreamableHTTPClientTransport} = require('@modelcontextprotocol/client');
assert.equal(process.env.NODE_TLS_REJECT_UNAUTHORIZED,undefined);
assert(process.env.NODE_EXTRA_CA_CERTS);

const chunks=[];
for await(const chunk of process.stdin) chunks.push(chunk);
const input=JSON.parse(Buffer.concat(chunks).toString('utf8'));
const endpoint=new URL(input.resource);
assert.equal(endpoint.protocol,'https:');
assert.equal(endpoint.hostname,'127.0.0.1');
assert.equal(endpoint.pathname,'/mcp');
assert(endpoint.port && !endpoint.username && !endpoint.password && !endpoint.search && !endpoint.hash);
const methods=[];
const protocols=new Set();
const transport=new StreamableHTTPClientTransport(endpoint,{
  authProvider:{token:async()=>input.bearer},
  requestInit:{headers:{Origin:endpoint.origin}},
  fetch:async(target,init={})=>{
    const url=new URL(target instanceof Request?target.url:String(target));
    if(url.origin!==endpoint.origin) throw Error('Fixture egress refused');
    const payload=typeof init.body==='string' ? JSON.parse(init.body):null;
    if(payload?.method) methods.push(payload.method);
    const version=payload?.params?._meta?.['io.modelcontextprotocol/protocolVersion'];
    if(version) protocols.add(version);
    return fetch(url,{...init,redirect:'error'});
  }
});
const client=new Client({name:'private-https-fixture',version:'0.0.1'},
  {capabilities:{},versionNegotiation:{mode:'auto',probe:{timeoutMs:5000,maxRetries:0}}});
function dual(x){
  assert.notEqual(x.isError,true);
  assert(x.structuredContent);
  assert.equal(x.content.length,1);
  assert.equal(x.content[0].type,'text');
  assert.deepEqual(JSON.parse(x.content[0].text),x.structuredContent);
  return x.structuredContent;
}
try{
  await client.connect(transport);
  const list=await client.listTools();
  assert.deepEqual(list.tools.map(t=>t.name).sort(),['fetch','search']);
  assert(list.tools.every(t=>t.annotations.readOnlyHint));
  const found=dual(await client.callTool({name:'search',arguments:{query:'amber'}}));
  assert.deepEqual(found.results,[input.listing]);
  const document=dual(await client.callTool({name:'fetch',arguments:{id:found.results[0].id}}));
  assert.deepEqual(document,input.document);
  assert.deepEqual(dual(await client.callTool({name:'search',
    arguments:{query:'10.5555/not-found'}})),{results:[]});
  const protocol=client.getNegotiatedProtocolVersion();
  assert.equal(protocol,'2026-07-28');
  assert.deepEqual([...protocols],['2026-07-28']);
  console.log(JSON.stringify({
    sdk:input.sdk,protocol,modernMeta:[...protocols],methods:[...new Set(methods)],
    toolCalls:3,dualJson:true,excerptSha256:createHash('sha256').update(document.text).digest('hex'),
    tls:'Node default certificate verification + per-process temporary CA',
    localOnly:true
  },null,2));
}finally{await client.close();}
