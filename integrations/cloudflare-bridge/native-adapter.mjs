import {snapshot,run} from "./worker.mjs";
import {nativeProgram} from "./stage-check.mjs";
const path="/workspace/stage.md";
const receiptKeys=["status","bytes","sha256","lineCount","exit"];
// Native adapter accepts only a host-owned workspace and fixed program.
export async function verifyNative(workspace){
  await workspace.fs.mkdir("/workspace",{recursive:true});
  let persisted;
  try{persisted=await workspace.fs.readFile(path,"utf8");}
  catch(error){if(error?.code!=="ENOENT")throw error;await workspace.fs.writeFile(path,snapshot.source);persisted=await workspace.fs.readFile(path,"utf8");}
  if(persisted!==snapshot.source)throw new Error("immutable fixture mismatch");
  const handle=await workspace.runtime.exec(nativeProgram,{backend:"codemode",input:{path},encoding:"utf8",timeoutMs:5000});
  try{
    const result=await handle.result();
    if(result.status!=="completed"||result.exitCode!==0||result.sync?.status!=="complete"||!result.value)throw new Error("native execution failed");
    const expected=await run("check");
    if(Object.keys(result.value).length!==receiptKeys.length||receiptKeys.some(k=>result.value[k]!==expected[k]))throw new Error("native receipt mismatch");
    return {...expected,...result.value};
  }finally{handle[Symbol.dispose]?.();}
}
