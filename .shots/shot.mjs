import { chromium } from 'playwright';
const [,, path, out, w='1440', h='900'] = process.argv;
const b = await chromium.launch({executablePath:'/home/yogya/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell'}); const p = await b.newPage({viewport:{width:+w,height:+h}});
const errs=[]; p.on('console',m=>{if(m.type()==='error')errs.push(m.text())}); p.on('pageerror',e=>errs.push(String(e)));
await p.goto('http://localhost:3000'+path,{waitUntil:'networkidle'}); await p.waitForTimeout(2500);
await p.screenshot({path:out,fullPage:true}); console.log(path,'errors',errs.slice(0,3)); await b.close();
