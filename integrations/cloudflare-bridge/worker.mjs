import {serveMcp} from "./mcp.mjs";
// Read-only, single-snapshot execution pilot. No network, shell, model or mutable workspace.
export const snapshot = {
  "workspace": "open-ass-verify-pilot",
  "repository": "BradKhan/open-ASS",
  "revision": "f37249c8d140e8b4f20691ae40b1b8d2e2af2ba4",
  "stage": "verify",
  "path": "context/stages/verify/CONTEXT.md",
  "references": [
    "AGENTS.md",
    "CONTEXT.md",
    "context/stages/verify/CONTEXT.md",
    "POLICY.md",
    "docs/integration-contract.md",
    "contracts/evidence.schema.json",
    "sops/standard.md"
  ],
  "source": "# Verification stage\n\n## Inputs\n- Accepted acceptance criteria, PR diff and head SHA, applicable test configuration.\n- Reported evidence and canonical `verify` references.\n\n## Process\n- Run independent CI and domain-appropriate checks at the exact PR head SHA.\n- Compare observed behavior against criteria and accepted specification.\n- Distinguish self-reported outputs from independently attested CI results.\n- Reopen implementation for failures; do not rewrite the criteria to pass.\n\n## Outputs\n- Review findings and links to actual CI runs, tests, and accepted evidence.\n- Hand off only eligible, authorized changes to `release`.\n\n## Permissions\n- Reviewer may reject work; executor may not approve their own change.\n- Do not disable required checks or merge without authorization.\n\n## References\n- Load from `context/routes.json` rather than copying policy content here.\n"
};
const encoder = new TextEncoder();
const headings = ["## Inputs","## Process","## Outputs","## Permissions","## References"];
async function digest(s) {
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",encoder.encode(s))), b=>b.toString(16).padStart(2,"0")).join("");
}
async function equal(a,b) {
  const x=await digest(a), y=await digest(b);
  let diff=0; for(let i=0;i<x.length;i++) diff|=x.charCodeAt(i)^y.charCodeAt(i);
  return diff===0;
}
export async function run(operation) {
  const common={version:"0.1",workspace:snapshot.workspace,repository:snapshot.repository,revision:snapshot.revision,stage:snapshot.stage,operation};
  if(operation==="discover") return {...common,status:"ok",references:snapshot.references};
  if(operation!=="check") throw new Error("unsupported operation");
  const lines=snapshot.source.split(/\r?\n/);
  if(lines.at(-1)==="") lines.pop();
  const positions=headings.map(h=>lines.indexOf(h));
  const valid=lines.length<=80 && positions.every((n,i)=>n>=0 && (i===0||n>positions[i-1]) && lines.slice(n+1,positions[i+1]??lines.length).some(s=>s.trim()&&!s.startsWith("#")));
  return {...common,status:valid?"ok":"failed",check:"icm-stage-contract",path:snapshot.path,bytes:encoder.encode(snapshot.source).length,sha256:await digest(snapshot.source),lineCount:lines.length,exit:valid?0:1};
}
function json(body,status=200) {
  return Response.json(body,{status,headers:{"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Content-Security-Policy":"default-src 'none'"}});
}
export default {async fetch(request,env) {
  const credential=env.BRIDGE_TOKEN, expiry=Number(env.BRIDGE_EXPIRY_MS);
  if(typeof credential!=="string"||credential.length<32||credential.length>256||!Number.isSafeInteger(expiry)||expiry<=Date.now()) return json({error:"unavailable"},503);
  const auth=request.headers.get("Authorization")||"";
  if(auth.length>263||!auth.startsWith("Bearer ")||!await equal(auth.slice(7),credential)) return json({error:"unauthorized"},401);
  if(new URL(request.url).pathname==="/mcp") return serveMcp(request,snapshot,run);
  if(request.method!=="GET") return json({error:"method_not_allowed"},405);
  const url=new URL(request.url);
  if(url.pathname!=="/v1/workspaces/"+snapshot.workspace+"/stages/"+snapshot.stage) return json({error:"scope_denied"},403);
  const params=url.searchParams;
  if([...params.keys()].length!==2||params.getAll("revision").length!==1||params.getAll("operation").length!==1) return json({error:"invalid_parameters"},400);
  if(params.get("revision")!==snapshot.revision) return json({error:"stale_revision"},409);
  const op=params.get("operation");
  if(op!=="discover"&&op!=="check") return json({error:"unsupported_operation"},403);
  const result=await run(op);
  return json(result,result.status==="ok"?200:422);
}};
