/* Independent official MCP TS SDK, no model and no external network.
   Parent sends a single ephemeral fixture config on stdin; never prints tokens. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';

const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const input = JSON.parse(Buffer.concat(chunks).toString('utf8'));
const sdkChoices={
  legacy:['mcp-sdk-legacy/client/index.js','mcp-sdk-legacy/client/streamableHttp.js'],
  v1:['@modelcontextprotocol/sdk/client/index.js','@modelcontextprotocol/sdk/client/streamableHttp.js'],
  v2:['@modelcontextprotocol/client','@modelcontextprotocol/client'],
};
assert(input.sdkFlavor in sdkChoices);
const {Client}=await import(sdkChoices[input.sdkFlavor][0]);
const {StreamableHTTPClientTransport}=await import(sdkChoices[input.sdkFlavor][1]);
const endpoint = new URL(input.resource);
assert.equal(endpoint.protocol, 'http:');
assert.equal(endpoint.hostname, '127.0.0.1');
assert.equal(endpoint.pathname, '/mcp');
assert(endpoint.port && endpoint.username === '' && endpoint.password === '' && !endpoint.search);

const requests = [];
const protocols = [];
const replies = [];
const probeErrors = [];
const headers = {Authorization: 'Bearer ' + input.bearer};
function hLater(headers){return new Headers(headers).get('mcp-protocol-version');}
const guardedFetch = async (target, init={}) => {
  const url = new URL(target instanceof Request ? target.url : String(target));
  if (url.origin !== endpoint.origin) throw Error('Fixture egress refused');
  // Capture protocol metadata only, not payloads, bearer values, or locations.
  let sentMethod;
  let offered;
  let requestMeta;
  if (typeof init.body === 'string') {
    let body;
    try {body=JSON.parse(init.body);} catch {}
    sentMethod=body?.method;
    offered=body?.params?.protocolVersion;
    requestMeta=body?.params?._meta?.['io.modelcontextprotocol/protocolVersion'];
  }
  const h = new Headers(init.headers);
  if (sentMethod) requests.push(sentMethod);
  if (requestMeta) metaVersions.add(requestMeta);
  if ((sentMethod==='initialize'||sentMethod==='server/discover') && offered) protocols.push(offered);
  if(sentMethod==='server/discover'&&hLater(init.headers)) protocols.push(hLater(init.headers));
  const result = await fetch(url,{...init,redirect:'error'});
  if ((sentMethod==='initialize'||sentMethod==='server/discover') && result.headers.get('content-type')?.includes('application/json')) {
    const message=await result.clone().json();
    if(message?.result?.protocolVersion) replies.push(message.result.protocolVersion);
    if(message?.error?.code!==undefined) probeErrors.push(message.error.code);
  }
  if(sentMethod && sentMethod!=='initialize' && h.get('mcp-protocol-version')) {
    observedHeaders.add(h.get('mcp-protocol-version'));
  }
  return result;
};
const observedHeaders = new Set();
const metaVersions = new Set();
const transport = new StreamableHTTPClientTransport(endpoint, {
  requestInit: {headers}, fetch: guardedFetch
});
const options={capabilities:{}};
if(input.sdkFlavor==='v2') options.versionNegotiation={mode:'auto',probe:{timeoutMs:5000,maxRetries:0}};
const client = new Client({name:'ecargo-independent-ts-fixture',version:'0.0.1'},options);
let calls=0;
function dual(result, name) {
  assert.notEqual(result.isError,true,name);
  assert(result.structuredContent && typeof result.structuredContent==='object',name+' structured');
  assert(Array.isArray(result.content),name+' content');
  const text=result.content.filter(value=>value.type==='text');
  assert.equal(text.length,1,name+' one JSON text item');
  assert.deepEqual(JSON.parse(text[0].text),result.structuredContent,name+' consistent JSON');
  return result.structuredContent;
}
async function invoke(name, args) {
  calls++;
  return client.callTool({name,arguments:args});
}
try {
  await client.connect(transport);
  const list = await client.listTools();
  assert.deepEqual(list.tools.map(t=>t.name).sort(),['fetch','search']);
  const tools={};
  for(const t of list.tools){
    assert.equal(t.annotations.readOnlyHint,true);
    assert.equal(t.annotations.destructiveHint,false);
    assert.equal(t.annotations.openWorldHint,false);
    assert(t.outputSchema);
    assert.equal(t.inputSchema.type,'object');
    const arg=t.name==='fetch'?'id':'query';
    assert(t.inputSchema.required.includes(arg));
    assert.equal(t.inputSchema.properties[arg].type,'string');
    tools[t.name]={readOnly:true,destructive:false,openWorld:false,outputSchema:true,argument:arg};
  }
  const search=dual(await invoke('search',{query:'amber'}),'search');
  assert.equal(search.results.length,1);
  assert.deepEqual(search.results[0],input.listing);
  const fetched=dual(await invoke('fetch',{id:search.results[0].id}),'fetch');
  assert.deepEqual(fetched,input.document);
  assert.equal(fetched.metadata.pdf_page,4);
  assert(fetched.metadata.attribution.includes('fictional'));
  assert.equal(fetched.metadata.license_url,'https://example.invalid/fixture-license');
  const noHit=dual(await invoke('search',{query:'10.5555/unavailable'}),'no hit');
  assert.deepEqual(noHit,{results:[]});
  const inaccessible=await invoke('fetch',{id:input.deniedId});
  const unknown=await invoke('fetch',{id:'ev1_'+'0'.repeat(64)});
  assert.equal(inaccessible.isError,true);
  assert.equal(unknown.isError,true);
  assert.deepEqual(inaccessible.content,unknown.content);
  assert(!JSON.stringify(inaccessible).includes(input.deniedId));
  // Verify citation metadata as evidence payload, not LLM-created citations.
  const receipt={
    transport:'StreamableHTTPClientTransport',
    language:'TypeScript SDK / Node.js',
    sdkVersion:input.sdkVersion,
    sdkFlavor:input.sdkFlavor,
    probeErrorCodes:probeErrors,
    nodeVersion:process.version,
    offeredProtocol:[...new Set(protocols)],
    negotiatedProtocol:[...new Set([...replies,...(client.getNegotiatedProtocolVersion?.()?[client.getNegotiatedProtocolVersion()]:[])])],
    protocolVersionHeaders:[...observedHeaders],
    perRequestMetaVersions:[...metaVersions],
    serverInfo:client.getServerVersion(),
    methods:[...new Set(requests)],
    tools,
    authenticatedToolCalls:calls,
    structuredAndTextJson:['search','fetch','no-hit'],
    returnedExcerptSha256:createHash('sha256').update(fetched.text).digest('hex'),
    canonicalCitationMetadata:true,
    deniedAndUnknownIdentical:true,
    noHit:0,
    externalHostRequests:0,
    generativeCalls:0
  };
  assert(receipt.offeredProtocol.length && receipt.negotiatedProtocol.length);
  if(input.sdkFlavor==='v2') assert.deepEqual(receipt.perRequestMetaVersions,['2026-07-28']);
  console.log(JSON.stringify(receipt,null,2));
} finally {
  await client.close();
}
