import { chromium } from 'playwright';
const b = await chromium.launch({executablePath:'/home/yogya/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell'}); const p = await b.newPage({viewport:{width:1440,height:900}});
await p.goto('http://localhost:3000/experiments/83d02528-d636-4ed9-8303-3993576ca402',{waitUntil:'networkidle'}); await p.waitForTimeout(2500);
const t = await p.evaluate(()=>{const h=[...document.querySelectorAll('h2,h3,div')].find(e=>e.textContent.trim().startsWith('Rescue and harm')); return h? h.parentElement.innerText.slice(0,900):'none'});
console.log(t); await b.close();
