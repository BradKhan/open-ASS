import {bindings, defineConfig, exports} from "cf/config";
import * as entrypoint from "./native-worker.mjs" with {type:"cf-worker"};
export default defineConfig({
  worker:{
    name:"openass-computer-pilot",
    entrypoint,
    compatibilityDate:"2026-12-12",
    compatibilityFlags:["nodejs_compat"],
    env:{LOADER:bindings.workerLoader()},
    exports:{PilotWorkspace:exports.durableObject({storage:"sqlite"})}
  }
});
