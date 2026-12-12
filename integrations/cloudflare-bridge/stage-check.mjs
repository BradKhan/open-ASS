// Shared deterministic checker. No environment bindings or network.
export async function checkStage(source) {
  const lines=source.split(/\r?\n/);
  if(lines.at(-1)==="") lines.pop();
  const headings=["## Inputs","## Process","## Outputs","## Permissions","## References"];
  const positions=headings.map(h=>lines.indexOf(h));
  const valid=lines.length<=80 && positions.every((n,i)=>n>=0 && (i===0||n>positions[i-1]) && lines.slice(n+1,positions[i+1]??lines.length).some(s=>s.trim()&&!s.startsWith("#")));
  const bytes=new TextEncoder().encode(source);
  const sha256=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
  return {status:valid?"ok":"failed",bytes:bytes.length,sha256,lineCount:lines.length,exit:valid?0:1};
}
// Fixed program: the host supplies the path, never the caller.
export const nativeProgram = 'import fs from "node:fs/promises";\n'+checkStage.toString()+'\nexport default async function(input) { return checkStage(await fs.readFile(input.path,"utf8")); }';
