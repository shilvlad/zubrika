import {defineConfig,devices} from '@playwright/test';
import {platform,arch} from 'node:os';
const baseURL=process.env.E2E_BASE_URL||'http://127.0.0.1:18080';
if(baseURL!=='http://127.0.0.1:18080') throw new Error('Visual tests require the isolated loopback stack');
export default defineConfig({
 testDir:'./visual',timeout:60000,expect:{timeout:12000,toHaveScreenshot:{animations:'disabled',caret:'hide',scale:'css',threshold:0.15,maxDiffPixelRatio:0.001}},
 snapshotPathTemplate:'{testDir}/snapshots/'+platform()+'-'+arch()+'/{projectName}/{arg}{ext}',
 outputDir:'./visual-results',reporter:[['list'],['html',{outputFolder:'visual-report',open:'never'}]],
 workers:2,retries:0,forbidOnly:!!process.env.CI,updateSnapshots:'none',
 use:{baseURL,locale:'ru-RU',timezoneId:'Europe/Moscow',reducedMotion:'reduce',trace:'retain-on-failure',screenshot:'only-on-failure'},
 projects:[
  {name:'desktop-chromium',use:{...devices['Desktop Chrome'],viewport:{width:1440,height:900}}},
  {name:'desktop-firefox',use:{...devices['Desktop Firefox'],viewport:{width:1440,height:900}}},
  {name:'desktop-webkit',use:{...devices['Desktop Safari'],viewport:{width:1440,height:900}}},
  {name:'iphone',use:{...devices['iPhone 13']}},
  {name:'android',use:{...devices['Pixel 7']}},
  {name:'ipad',use:{...devices['iPad Mini']}}
 ]
});
