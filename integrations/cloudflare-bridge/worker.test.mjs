import {test} from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import worker,{run,snapshot} from "./worker.mjs";
const token="local-test-only-".repeat(4);
const env={BRIDGE_TOKEN:token,BRIDGE_EXPIRY_MS:String(Date.now()+60000)};
const path="/v1/workspaces/"+snapshot.workspace+"/stages/"+snapshot.stage;
const url="https://example.invalid"+path+"?revision="+snapshot.revision+"&operation=check";
const request=(u=url,headers={Authorization:"Bearer "+token},method="GET",e=env)=>worker.fetch(new Request(u,{method,headers}),e);
test("pinned Git bytes and local ICM context plan agree",async()=>{
  const raw=execFileSync("git",["show",snapshot.revision+":"+snapshot.path]);
  assert.equal(raw.toString("utf8"),snapshot.source);
  const registry=JSON.parse(execFileSync("git",["show",snapshot.revision+":context/routes.json"],{encoding:"utf8"}));
  assert.deepEqual(snapshot.references,["AGENTS.md","CONTEXT.md",registry.stages.verify.context,...registry.stages.verify.references]);
  const result=await run("check");
  assert.equal(result.sha256,createHash("sha256").update(raw).digest("hex"));
  assert.equal(result.bytes,raw.length);
  assert.equal(result.exit,0);
});
test("HTTP and local normalized receipts match; read-only replay is stable",async()=>{
  for(const op of ["discover","check"]){
    const target=url.replace("operation=check","operation="+op);
    for(let i=0;i<2;i++){
      const response=await request(target);
      assert.equal(response.status,200);
      assert.deepEqual(await response.json(),await run(op));
      assert.equal(response.headers.get("Cache-Control"),"no-store");
    }
  }
});
test("authorization, scope, expiry, stale revision, method and parameter negative controls",async()=>{
  assert.equal((await request(url,{})).status,401);
  assert.equal((await request(url,{Authorization:"Bearer wrong"})).status,401);
  assert.equal((await request(url,{}, "GET",{})).status,503);
  assert.equal((await request(url,{Authorization:"Bearer "+token},"GET",{...env,BRIDGE_EXPIRY_MS:"0"})).status,503);
  assert.equal((await request(url.replace(snapshot.workspace,"other-tenant"))).status,403);
  assert.equal((await request(url.replace("/stages/verify","/stages/release"))).status,403);
  assert.equal((await request(url.replace(snapshot.revision,"0".repeat(40)))).status,409);
  assert.equal((await request(url.replace("operation=check","operation=exec"))).status,403);
  assert.equal((await request(url+"&operation=check")).status,400);
  assert.equal((await request(url+"&path=../../etc/passwd")).status,400);
  assert.equal((await request(url,undefined,"POST")).status,405);
});

test("stateless MCP discovery, receipt parity and negative controls",async()=>{
 const endpoint="https://example.invalid/mcp";
 const headers={Authorization:"Bearer "+token,"Content-Type":"application/json",Accept:"application/json, text/event-stream"};
 const rpc=(message,h=headers)=>worker.fetch(new Request(endpoint,{method:"POST",headers:h,body:JSON.stringify(message)}),env);
 const send=async(method,params={},id=1)=>{const r=await rpc({jsonrpc:"2.0",id,method,params});assert.equal(r.status,200);return (await r.json()).result;};
 const init=await send("initialize",{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"test",version:"1"}});
 assert.equal(init.protocolVersion,"2025-06-18");
 assert.equal((await rpc({jsonrpc:"2.0",method:"notifications/initialized"})).status,202);
 assert.equal((await send("tools/list")).tools.length,2);
 const args={workspace:snapshot.workspace,stage:snapshot.stage,revision:snapshot.revision};
 for(const [name,op] of [["openass_workspace_discover","discover"],["openass_workspace_check","check"]]){
  const r=await send("tools/call",{name,arguments:args});
  assert.equal(r.isError,false);assert.deepEqual(JSON.parse(r.content[0].text),await run(op));
 }
 for(const a of [{...args,workspace:"other"},{...args,revision:"stale"},{...args,path:"secret"}])assert.equal((await send("tools/call",{name:"openass_workspace_check",arguments:a})).isError,true);
 assert.equal((await send("tools/call",{name:"exec",arguments:args})).isError,true);
 const msg={jsonrpc:"2.0",id:2,method:"tools/list"};
 assert.equal((await rpc(msg,{...headers,Authorization:"Bearer wrong"})).status,401);
 assert.equal((await rpc(msg,{...headers,Origin:"https://untrusted.invalid"})).status,403);
 assert.equal((await rpc(msg,{...headers,Accept:"application/json"})).status,406);
 assert.equal((await rpc(msg,{...headers,"MCP-Protocol-Version":"bad"})).status,400);
 assert.equal((await rpc({...msg,padding:"x".repeat(9000)})).status,400);
 assert.equal((await worker.fetch(new Request(endpoint,{headers}),env)).status,405);
});

test("native program reads real file and preserves deterministic receipt",async()=>{
 const {nativeProgram}=await import("./stage-check.mjs");
 const fs=await import("node:fs/promises"),os=await import("node:os"),path=await import("node:path");
 const dir=await fs.mkdtemp(path.join(os.tmpdir(),"openass-native-"));
 try{
  const file=path.join(dir,"stage.md");await fs.writeFile(file,snapshot.source);
  const module=await import("data:text/javascript;base64,"+Buffer.from(nativeProgram).toString("base64"));
  const result=await module.default({path:file}),expected=await run("check");
  for(const key of ["status","bytes","sha256","lineCount","exit"])assert.equal(result[key],expected[key]);
  await fs.writeFile(file,"wrong");
  assert.equal((await module.default({path:file})).exit,1);
 }finally{await fs.rm(dir,{recursive:true,force:true});}
});
test("native adapter rejects corrupted fixture and forged or failed execution",async()=>{
 const {verifyNative}=await import("./native-adapter.mjs");
 const {checkStage}=await import("./stage-check.mjs");
 const actual=await checkStage(snapshot.source);
 const fake=(source,value=actual,status="completed")=>({
  fs:{mkdir:async()=>{},readFile:async()=>source},
  runtime:{exec:async()=>({result:async()=>({status,exitCode:status==="completed"?0:1,sync:{status:"complete"},value})})}
 });
 assert.deepEqual(await verifyNative(fake(snapshot.source)),await run("check"));
 await assert.rejects(()=>verifyNative(fake("corrupt")),/immutable fixture mismatch/);
 await assert.rejects(()=>verifyNative(fake(snapshot.source,{...actual,sha256:"wrong"})),/native receipt mismatch/);
 await assert.rejects(()=>verifyNative(fake(snapshot.source,actual,"failed")),/native execution failed/);
});
test("native dispatch cannot bypass bridge authorization or revision checks",async()=>{
 const {handleRequest}=await import("./worker.mjs");
 let calls=0;
 const execute=async op=>{calls++;return run(op);};
 assert.equal((await handleRequest(new Request(url),env,execute)).status,401);
 assert.equal((await handleRequest(new Request(url.replace(snapshot.revision,"0".repeat(40)),{headers:{Authorization:"Bearer "+token}}),env,execute)).status,409);
 assert.equal(calls,0);
 assert.equal((await handleRequest(new Request(url,{headers:{Authorization:"Bearer "+token}}),env,execute)).status,200);
 assert.equal(calls,1);
});
