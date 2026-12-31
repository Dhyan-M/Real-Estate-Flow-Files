// Run with an isolated, reindexed source under tmp, a new image, and a JSON case file.
// No identifiers, credentials, or reference text are stored in the test.
import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { randomUUID, randomInt, createHash } from "node:crypto";
import { strict as assert } from "node:assert";
import { setTimeout as wait } from "node:timers/promises";
import fs from "node:fs";
import path from "node:path";

const [source, original, config] = process.argv.slice(2);
const { cases, position, combined } = JSON.parse(fs.readFileSync(config, "utf8").replace(/^\uFEFF/,""));
assert(fs.realpathSync(source).startsWith(fs.realpathSync("tmp")+path.sep));
const tmp = fs.mkdtempSync(path.resolve("tmp", "visual-upload-"));
fs.cpSync(source,tmp,{recursive:true});
const port = "8849", url = "http://127.0.0.1:"+port;
assert(!await fetch(url).catch(()=>null));
const state = async () => (await fetch(url+"/api/state")).json();
const hash = b => createHash("sha256").update(b).digest("hex");
const id = hash(fs.readFileSync(original));
const name = "Demo "+randomUUID().slice(0,8);
let server, browser, page, count;
const errors = [];
async function stop(){
  if (server && server.exitCode===null && !server.signalCode) {
    const done = once(server,"exit");
    server.kill();
    await done;
  }
}
async function start(){
  server = spawn(process.platform==="win32"?".venv/Scripts/python.exe":"python",
    ["-m","uvicorn","server:app","--host","127.0.0.1","--port",port,"--no-access-log","--log-level","warning"],
    {stdio:"inherit", env:{...process.env,FLOW_DATA:tmp,FLOW_MODE:"demo",FLOW_TEST_MEMORY:"0",
      PYTHON_DOTENV_DISABLED:"1",OPENAI_API_KEY:"",FLOW_CLOUD_DAILY_CALLS:"0"}});
  for(let i=0;i<120;i++){
    assert.equal(server.exitCode,null);
    if(await fetch(url+"/api/health").then(r=>r.ok).catch(()=>false))return;
    if(await fetch(url+"/api/state").then(r=>r.ok).catch(()=>false))return;
    await wait(500);
  }
  throw Error("Server failed to start");
}
async function show(){
  await page.goto(url);
  await page.locator(".strip,.login").first().waitFor();
  const explore=page.getByText("Explore demo account",{exact:true});
  if(await explore.isVisible())await explore.click();
  await page.locator(".strip").waitFor();
}
async function choose(){
  await page.getByTitle("Add photograph",{exact:true}).click();
  await page.locator("article input[type=file]").last().setInputFiles(original);
}
async function check(query,limit,voice=false){
  const reply = page.waitForResponse(r=>r.url().endsWith("/api/ask"),{timeout:45000});
  if(voice){
    await page.evaluate(transcript=>{
      window.SpeechRecognition=class {
        start(){const t=[{transcript,confidence:1}];t.isFinal=true;this.onresult({resultIndex:0,results:[t]});this.onend()}
        abort(){} stop(){}
      };
    },query);
    await page.getByTitle("Voice search",{exact:true}).click();
    await page.getByRole("button",{name:"Send question",exact:true}).click();
  }else{
    await page.locator("#query").fill(query);
    await page.locator("#query").press("Enter");
  }
  const result=await reply;
  assert.equal(result.request().postDataJSON().context.voice,voice);
  const answer=await result.json();
  const rank=answer.photos?.findIndex(r=>r.id===id)+1;
  console.log(voice?"speech transcript":"typed",query,answer.kind,"rank",rank);
  assert(rank && rank<=limit);
  const img=page.locator("button.result img").nth(rank-1);
  await img.evaluate(i=>i.scrollIntoView({block:"center"}));
  assert((await img.getAttribute("src")).includes(id));
  await img.evaluate(i=>i.decode());
  assert(await img.evaluate(i=>i.naturalWidth>0));
  assert((await img.locator("..").innerText()).includes(name));
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:path.join(tmp,(page.viewportSize().width<600?"mobile-":"desktop-")+(voice?"voice.png":"results.png"))});
  await page.getByRole("dialog").getByTitle("Close",{exact:true}).first().click();
  await page.getByRole("dialog").waitFor({state:"hidden"});
}
try{
  console.log(tmp);
  await start();
  const initial=await state();
  count=initial.photos.length;
  assert(!initial.photos.some(p=>p.id===id));
  assert(!initial.cloudReady);
  browser=await chromium.launch({channel:"chrome",headless:true,args:["--disable-gpu","--use-fake-device-for-media-stream"]});
  const context=await browser.newContext({permissions:["microphone","camera","geolocation"],geolocation:position,viewport:{width:1280,height:920}});
  page=await context.newPage();
  page.setDefaultTimeout(60000);
  page.on("pageerror",e=>errors.push(e.message));
  await page.route("**/*",r=>r.request().url().startsWith(url+"/")?r.continue():r.abort());
  await page.addInitScript(()=>{
    sessionStorage.setItem("flow.allow.browser","yes");
    localStorage.setItem("flow.voice.v3",JSON.stringify({provider:"browser",auto:false,output:"local"}));
  });
  await show();
  await choose();
  await page.locator(".uploadFields section select").first().selectOption("pending");
  await page.getByRole("button",{name:"Add new client"}).click();
  await page.getByLabel("Full name",{exact:true}).fill(name);
  await page.getByLabel("Contact number",{exact:true}).fill("000"+randomInt(1000000,10000000));
  await page.getByRole("switch",{name:"Auto update location"}).check();
  await page.locator(".uploadDevice").getByText(/Device pin/).waitFor();
  await page.getByRole("button",{name:/Save & index/}).click();
  await page.locator(".job").getByText(new RegExp("^"+(count+1)+" searchable photo")).waitFor({timeout:90000});
  await page.getByRole("button",{name:"Dismiss indexing summary"}).click();
  const saved=await state();
  const row=saved.photos.find(p=>p.id===id);
  assert.equal(saved.photos.length,count+1);
  assert.equal(row.client,saved.clients.find(c=>c.name===name).id);
  assert.equal(row.geo.display.lat,position.latitude);
  assert(!row.landmark && row.uploadedAt && row.features && !row.sites.length);
  assert.equal(hash(fs.readFileSync(path.join(tmp,id))),id);
  console.log("verified upload",count,"->",saved.photos.length,row.features.version);
  for(const [q,limit] of cases)await check(q,limit);
  await check(combined,1);
  await check(...cases[0],true);
  // Reload the mounted library after switching between speech and keyboard modes.
  await show();
  await choose();
  await page.getByText(/1 duplicates/).waitFor();
  assert.equal((await state()).photos.length,count+1);
  await stop();
  await start();
  await page.setViewportSize({width:390,height:844});
  await show();
  assert.equal((await state()).photos.length,count+1);
  await check(...cases[0]);
  await check(...cases[1],true);
  assert.deepEqual(errors,[]);
  console.log("PASS duplicate, restart, mobile, voice, thumbnails, association");
}finally{
  if(page)await page.screenshot({path:path.join(tmp,"last.png")}).catch(()=>{});
  await browser?.close();
  await stop();
}
