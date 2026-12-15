const {chromium, firefox} = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const [phase='after', engine='chrome'] = process.argv.slice(2);
const urls = JSON.parse(process.env.QA_PAGES);
const folder = 'qa/evidence/' + phase + '/' + engine;
fs.mkdirSync(folder,{recursive:true});
const data = {checks:[],errors:[],axe:{},timings:{},actions:[]};
const save = () => fs.writeFileSync(folder+'/results.json', JSON.stringify(data,null,2));
const sizes = [1440,320,375,390,425,768,1024,1280,1920];
const major = name => !/_(add|change|history|delete)$/.test(name) || name==='password_change';
const prohibited = /myapp_(payment|designversion)_(add|delete)$|myapp_booking_(add|delete)$|myapp_airoomdesign_add$/;
const baseline = ['index','myapp_registermodel_add','myapp_booking','myapp_payment','myapp_airoomdesign','chatbot_chatconversation','auth_group_add','password_change','myapp_portfolio','myapp_category_delete'];
async function run() {
    const browser = engine==='firefox' ? await firefox.launch() : await chromium.launch({channel:engine});
    data.version=browser.version();
    const ctx = await browser.newContext({baseURL:process.env.QA_BASE, reducedMotion:'reduce',viewport:{width:1440,height:960}});
    await ctx.route('**/*', route => route.request().url().startsWith(process.env.QA_BASE+'/') ? route.continue() : route.abort());
    const page = await ctx.newPage();
    page.setDefaultTimeout(6500);
    let current='login';
    page.on('pageerror', error => data.errors.push([current,error.message]));
    page.on('response', r=>{if(r.status()>=400)data.errors.push([current,r.status(),new URL(r.url()).pathname])});
    async function measure(name, capture, audit) {
        current=name;
        await page.evaluate(()=>document.fonts.ready);
        data.timings[name]=await page.evaluate(()=>Math.round(performance.getEntriesByType('navigation')[0].loadEventEnd));
        for(const theme of ['light','dark']){
            await page.evaluate(mode=>{
                document.documentElement.dataset.theme=mode;
                localStorage.setItem('theme',mode);
                window.dispatchEvent(new Event('panel-theme'));
            },theme);
            for(const width of sizes){
                await page.setViewportSize({width,height:width<600?850:960});
                const state=await page.evaluate(async()=>{
                    await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
                    if (document.querySelector('canvas')) await new Promise(r=>setTimeout(r,220));
                    const root=document.documentElement;
                    const charts=[...document.querySelectorAll('canvas')];
                    return {overflow:root.scrollWidth-root.clientWidth,
                        charts:charts.filter(el=>window.Chart?.getChart(el)).length,
                        missing:charts.filter(el=>!window.Chart?.getChart(el)).length};
                });
                data.checks.push({name,theme,width,...state});
                if(capture && [1440,390].includes(width) && (theme==='light'||name==='index')) {
                    await page.screenshot({path:folder+'/'+name+'-'+width+'-'+theme+'.png',animations:'disabled',fullPage:true});
                }
                if(audit && (width===1440 || width===390)){
                    if(!await page.evaluate(()=>!!window.axe))await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
                    data.axe[name+'-'+theme+'-'+width]=await page.evaluate(async()=>{
                        const result=await axe.run({preload:false,runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}});
                        return result.violations.map(v=>({id:v.id,n:v.nodes.length,examples:v.nodes.slice(0,3).map(n=>[n.target.join(' '),n.failureSummary.slice(0,250)])}));
                    });
                }
            }
        }
        save();
    }
    try {
        await page.goto('/admin/login/');
        await measure('login',true,engine==='chrome');
        await page.fill('#id_username','owner');
        await page.fill('#id_password',process.env.QA_PASS);
        await page.click('#login-form input[type=submit]');
        await page.waitForSelector('#panel-nav',{state:'attached'});
        data.actions.push('login');
        const subset=process.argv.slice(4);
        const pages=Object.keys(urls).filter(n=>!prohibited.test(n) &&
            (!subset.length || subset.includes(n)) && (phase==='before'?baseline.includes(n):true));
        for(const name of pages){
            current=name;
            const response=await page.goto(urls[name]);
            if(response.status()!==200){save();continue;}
            await measure(name,engine==='chrome'&&(major(name)||baseline.includes(name)),engine==='chrome');
        }
        current='actions';
        await page.goto('/admin/');
        assert.equal(await page.locator('canvas').count(),8);
        await page.click('.topbar [data-theme-switch]');
        const mode=await page.locator('html').getAttribute('data-theme');
        await page.reload();
        assert.equal(await page.locator('html').getAttribute('data-theme'),mode);
        data.actions.push('theme persistence');
        await page.click('.topbar [data-menu]');
        assert(await page.locator('html.compact').count());
        await page.click('.topbar [data-menu]');
        await page.setViewportSize({width:375,height:800});
        await page.click('.topbar [data-menu]');
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('.mobile-open').count(),0);
        data.actions.push('desktop and mobile menu');
        await page.selectOption('#period-form select','custom');
        assert(await page.locator('input[name=start][type=date]').isVisible());
        await page.selectOption('#period-form select','today');
        await page.click('#period-form button');
        await page.waitForURL(/period=today/);
        await page.click('#orders a[href*="page="]');
        await page.waitForURL(/page=2/);
        data.actions.push('date filter and pagination');
        await page.goto(urls.myapp_airoomdesign);
        await page.click('[data-grid-toggle]');
        assert(await page.locator('.design-table').isVisible());
        await page.click('[data-grid-toggle]');
        await page.locator('.compare img').first().click();
        await page.waitForSelector('dialog[open]');
        await page.keyboard.press('Escape');
        data.actions.push('AI grid, preview and Escape');
        await page.goto(urls.myapp_category_delete.replace('/delete/','/change/'));
        await page.click('a.deletelink');
        await page.click('dialog button');
        data.actions.push('deletion review closed');
        await page.goto(urls.myapp_category_add);
        await page.fill('#id_catname','QA Studio');
        await page.click('[name=_save]');
        await page.waitForURL('**/admin/myapp/category/');
        assert((await page.locator('#result_list').innerText()).includes('QA Studio'));
        await page.goto(urls.myapp_category_add);
        await page.fill('#id_catname','qa studio');
        await page.click('[name=_save]');
        await page.waitForSelector('.errorlist');
        data.actions.push('category save and duplicate rejection');
        await page.goto(urls.myapp_portfolio_add);
        await page.setInputFiles('#id_sampleimage','myapp/static/images/kitchen2.jpg');
        await page.waitForSelector('.upload-preview');
        data.actions.push('upload preview');
        await page.fill('.global-search input','Riya');
        await page.press('.global-search input','Enter');
        await page.waitForURL(/search/);
        await page.click('.topbar summary');
        await page.click('.topbar form[action*="logout"] button');
        await page.waitForURL(/logout/);
        data.actions.push('global search and POST logout');
    } finally {
        save();
        console.log(folder,data.checks.length,'layout checks',data.errors.slice(0,6),data.actions);
        await browser.close();
    }
}
run().catch(e=>{console.error(e.message);process.exitCode=1});
