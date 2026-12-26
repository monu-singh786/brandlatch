// Optional integration check using the official MCP TypeScript SDK installed for testing.
// The only style approved here is the bundled fictional, isolated example.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {cpSync, existsSync, mkdtempSync, readFileSync, realpathSync, readdirSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {Client} from "@modelcontextprotocol/sdk/client/index.js";
import {StdioClientTransport} from "@modelcontextprotocol/sdk/client/stdio.js";

const base=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../",import.meta.url));
const python=process.argv[3]||"python3";
const script=join(base,"mcp","server.py");
const skill=join(base,"skills","brandlatch");
const cli=join(skill,"scripts","brandlatch.py");
const project=realpathSync(mkdtempSync(join(process.argv[4]||tmpdir(),"BrandLatch sample ")));
cpSync(join(skill,"assets","product-sample"),project,{recursive:true,force:false,errorOnExist:true});
const snapshot=()=>readdirSync(project).sort();
const start=snapshot();

async function session(write,work) {
  const client=new Client({name:"brandlatch-integration",version:"1.0.0"});
  const transport=new StdioClientTransport({command:python,args:["-I","-B",script,"--project",project,...(write?["--allow-outputs"]:[])],stderr:"pipe"});
  let diagnostics=0;
  transport.stderr.on("data",chunk=>diagnostics+=chunk.length);
  try{
    await client.connect(transport,{timeout:12000});
    await client.ping();
    const {tools}=await client.listTools();
    assert.equal(tools.length,write?4:2);
    for (const tool of tools){
      assert.equal(tool.annotations.readOnlyHint,/^(check|verify)_/.test(tool.name));
      assert.equal(tool.annotations.destructiveHint,false);
      assert.equal(tool.annotations.openWorldHint,false);
    }
    async function invoke(name,args={},failure=false){
      const result=await client.callTool({name,arguments:args});
      assert.equal(result.isError,failure);
      assert.deepEqual(JSON.parse(result.content[0].text),result.structuredContent);
      const text=JSON.stringify(result);
      assert(!text.includes(project)&&!text.includes("Salted Caramel")&&!text.includes("Melt Parade"));
      return result.structuredContent;
    }
    await work(invoke);
  } finally {
    await client.close();
    assert.equal(diagnostics,0);
  }
}
await session(false,async call=>{
  await assert.rejects(call("preview_product_style",{run:"draft"}));
  assert.deepEqual(snapshot(),start);
});
let style,plan,receipt;
await session(true,async call=>{
  const preview=await call("preview_product_style",{run:"draft"});
  assert.equal(preview.status,"draft");
  assert(existsSync(join(project,preview.local_review)));
  assert(!existsSync(join(project,"approved")));
  await assert.rejects(call("approve_style",{run:"draft"}));
  await assert.rejects(call("preview_product_style",{run:"../escape"}));
  const refused=await call("check_product_series",{style:"0".repeat(64)},true);
  assert.equal(refused.ok,false);
  // Simulate the test owner's approval via the separate CLI entirely outside MCP.
  style=JSON.parse(execFileSync(python,["-B",cli,"style-lock","--style","style.json","--products","products.json","--approve","preview-draft","--expect",preview.preview,"--out","approved"],{cwd:project,encoding:"utf8"})).style;
  const checked=await call("check_product_series",{style});
  assert.equal(checked.count,6);
  assert.equal(checked.repeated_photos,0);
  plan=checked.plan;
  const oldPlan=await call("render_product_series",{run:"wrong",style,plan:"1".repeat(64)},true);
  assert.equal(oldPlan.code,"PLAN_CHANGED");
  assert(!existsSync(join(project,"series-wrong")));
  const rendered=await call("render_product_series",{run:"final",style,plan});
  receipt=rendered.receipt;
  assert.equal(rendered.count,6);
  assert.equal(rendered.over_product,0);
  assert.equal(rendered.outside,0);
  const before=readFileSync(join(project,"series-final/campaign.json"));
  const duplicate=await call("render_product_series",{run:"final",style,plan},true);
  assert.equal(duplicate.code,"EXISTS");
  assert(before.equals(readFileSync(join(project,"series-final/campaign.json"))));
});
await session(false,async call=>{
  const checked=await call("verify_product_series",{style,plan,receipt,run:"final"});
  assert.equal(checked.replay_matches,true);
  assert.equal(checked.count,6);
  assert.equal(checked.cropped+checked.resized+checked.outside+checked.over_product,0);
});
console.log("Official MCP client passed. Three process launches, discovery, ping, preview, independent sample approval, six posters, replay, stale-plan and overwrite protections.");
