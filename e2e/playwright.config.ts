import {defineConfig, devices} from '@playwright/test';
const baseURL=process.env.E2E_BASE_URL || 'http://127.0.0.1:18080';
const url=new URL(baseURL);
const local=url.hostname==='127.0.0.1' && url.protocol==='http:';
if(!local && baseURL!=='https://zubrika-dev.iteko.su') throw new Error('Only isolated loopback or approved DEV allowed');
if(!local && (!process.env.E2E_EMAIL || !process.env.E2E_PASSWORD || !process.env.E2E_BASIC_USER || !process.env.E2E_BASIC_PASSWORD)) throw new Error('DEV needs dedicated test account and Basic Auth credentials');
export default defineConfig({
 testDir:'./tests', timeout:60000, expect:{timeout:12000}, fullyParallel:false,
 workers:local?2:1, retries:0, forbidOnly:!!process.env.CI,
 grep:local?undefined:/@smoke/, reporter:[['list'],['html',{open:'never'}]],
 use:{baseURL,trace:'retain-on-failure',screenshot:'only-on-failure',video:'retain-on-failure',
 httpCredentials:local?undefined:{username:process.env.E2E_BASIC_USER!,password:process.env.E2E_BASIC_PASSWORD!}},
 projects:[
 {name:'desktop-chromium',use:{...devices['Desktop Chrome']}},
 {name:'desktop-firefox',use:{...devices['Desktop Firefox']}},
 {name:'desktop-webkit',use:{...devices['Desktop Safari']}},
 {name:'iphone',use:{...devices['iPhone 13']}},
 {name:'android',use:{...devices['Pixel 7']}},
 {name:'ipad',use:{...devices['iPad Mini']}},
 ]
});
