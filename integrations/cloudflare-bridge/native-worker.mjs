import {DurableObject} from "cloudflare:workers";
import {Workspace} from "@cloudflare/computer";
import {CodemodeBackend} from "@cloudflare/computer/backends/codemode";
import {snapshot,run,handleRequest} from "./worker.mjs";
import {verifyNative} from "./native-adapter.mjs";

// One explicitly scoped pilot, not a multi-tenant or arbitrary-code gateway.
export class PilotWorkspace extends DurableObject {
  constructor(ctx,env){
    super(ctx,env);
    this.workspace=new Workspace({storage:ctx.storage,backends:[new CodemodeBackend({
      loader:env.LOADER,root:"/workspace",access:"read-only",globalOutbound:null,
      defaultTimeoutMs:5000,maxTimeoutMs:5000,maxCapabilityCalls:16,
      maxCapabilityRequestBytes:16384,maxCapabilityResponseBytes:16384,maxStdioBytes:4096
    })]});
  }
  async check(){
    if(!this.inflight){
      this.inflight=verifyNative(this.workspace).finally(()=>{this.inflight=null;});
    }
    return this.inflight;
  }
}
export default {
  async fetch(request,env,ctx){
    try{
      return await handleRequest(request,env,async operation=>{
        if(operation==="discover")return run(operation);
        if(operation!=="check")throw new Error("unsupported operation");
        const obj=ctx.exports.PilotWorkspace.getByName(snapshot.workspace+":"+snapshot.revision);
        return obj.check();
      });
    }catch{
      return Response.json({error:"native_execution_unavailable"},{status:503,headers:{"Cache-Control":"no-store"}});
    }
  }
};
