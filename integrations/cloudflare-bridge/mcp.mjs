// Stateless Streamable HTTP MCP pilot. Authorization is enforced by the Worker before dispatch.
const VERSION="2025-06-18", SUPPORTED=new Set([VERSION,"2025-03-26"]), LIMIT=8192;
const schema={type:"object",properties:{workspace:{type:"string"},stage:{type:"string"},revision:{type:"string"}},required:["workspace","stage","revision"],additionalProperties:false};
const tools=[
 {name:"openass_workspace_discover",description:"Discover pinned authorized ICM stage references.",inputSchema:schema},
 {name:"openass_workspace_check",description:"Verify pinned ICM stage and return deterministic receipt.",inputSchema:schema}
].map(x=>({...x,annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false}}));
const response=(body,status=200)=>Response.json(body,{status,headers:{"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
const error=(id,code,message)=>response({jsonrpc:"2.0",id,error:{code,message}});
async function readBody(request){
 if(Number(request.headers.get("content-length"))>LIMIT||!request.body)throw new Error("invalid body");
 const reader=request.body.getReader(), chunks=[];let size=0;
 try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>LIMIT){await reader.cancel();throw new Error("too large");}chunks.push(value);}}
 finally{reader.releaseLock();}
 const bytes=new Uint8Array(size);let pos=0;for(const c of chunks){bytes.set(c,pos);pos+=c.length;}
 return new TextDecoder("utf-8",{fatal:true}).decode(bytes);
}
export async function serveMcp(request,snapshot,run){
 if(request.headers.has("Origin"))return response({error:"origin_denied"},403);
 if(new URL(request.url).search)return response({error:"invalid_parameters"},400);
 if(request.method!=="POST")return new Response(null,{status:405,headers:{Allow:"POST","Cache-Control":"no-store"}});
 if((request.headers.get("Content-Type")||"").split(";")[0].trim().toLowerCase()!=="application/json")return response({error:"unsupported_media_type"},415);
 const accept=(request.headers.get("Accept")||"").split(",").map(x=>x.split(";")[0].trim().toLowerCase());
 if(!accept.includes("application/json")||!accept.includes("text/event-stream"))return response({error:"not_acceptable"},406);
 const protocol=request.headers.get("MCP-Protocol-Version");
 if(protocol&&!SUPPORTED.has(protocol))return response({error:"unsupported_protocol"},400);
 let raw;try{raw=await readBody(request);}catch{return response({error:"invalid_or_oversize_body"},400);}
 let msg;try{msg=JSON.parse(raw);}catch{return error(null,-32700,"Parse error");}
 const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
 if(!obj(msg)||msg.jsonrpc!=="2.0"||typeof msg.method!=="string")return error(null,-32600,"Invalid request");
 if(!Object.hasOwn(msg,"id"))return new Response(null,{status:202,headers:{"Cache-Control":"no-store"}});
 if(!(typeof msg.id==="string"||Number.isSafeInteger(msg.id)))return error(null,-32600,"Invalid id");
 const id=msg.id,params=msg.params===undefined?{}:msg.params;
 if(!obj(params))return error(id,-32602,"Invalid params");
 const result=x=>response({jsonrpc:"2.0",id,result:x});
 if(msg.method==="initialize"){
  if(typeof params.protocolVersion!=="string")return error(id,-32602,"Protocol version required");
  return result({protocolVersion:SUPPORTED.has(params.protocolVersion)?params.protocolVersion:VERSION,capabilities:{tools:{listChanged:false}},serverInfo:{name:"openass-hosted-pilot",version:"0.1.0"}});
 }
 if(msg.method==="ping")return result({});
 if(msg.method==="tools/list"){if(Object.keys(params).length)return error(id,-32602,"Unsupported parameters");return result({tools});}
 if(msg.method!=="tools/call")return error(id,-32601,"Method not found");
 const fail=message=>result({isError:true,content:[{type:"text",text:message}]});
 const a=params.arguments;
 if(Object.keys(params).some(k=>k!=="name"&&k!=="arguments")||!obj(a)||Object.keys(a).length!==3||["workspace","stage","revision"].some(k=>typeof a[k]!=="string"))return fail("Invalid scope arguments");
 if(a.workspace!==snapshot.workspace||a.stage!==snapshot.stage)return fail("Scope denied");
 if(a.revision!==snapshot.revision)return fail("Stale revision");
 const op=params.name==="openass_workspace_discover"?"discover":params.name==="openass_workspace_check"?"check":null;
 if(!op)return fail("Unsupported operation");
 const receipt=await run(op);
 return result({isError:receipt.status!=="ok",content:[{type:"text",text:JSON.stringify(receipt)}]});
}
