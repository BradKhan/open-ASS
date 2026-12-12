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
