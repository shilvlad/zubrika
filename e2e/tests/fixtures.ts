import {test as base,expect,type Page} from '@playwright/test';
import {randomUUID} from 'node:crypto';
export const remote=!!process.env.E2E_BASE_URL?.startsWith('https://');
export const test=base.extend<{student:Page}>({
 student:async({page},use)=>{
   const email=remote?process.env.E2E_EMAIL!: 'e2e-'+randomUUID()+'@example.com';
   const password=remote?process.env.E2E_PASSWORD!:'test-password-123';
   if(!remote){
     const origin=new URL(process.env.E2E_BASE_URL||'http://127.0.0.1:18080').origin;
     const r=await page.request.post('/api/v1/auth/register',{headers:{Origin:origin},data:{email,password,display_name:'E2E Ученик',current_grade:7}});
     expect(r.status()).toBe(201);
     const {test_verification_token:token}=await r.json();
     const v=await page.request.post('/api/v1/auth/verify',{headers:{Origin:origin},data:{token}});
     expect(v.ok()).toBeTruthy();
   }
   await page.goto('/#home');
   await page.getByLabel('Email',{exact:true}).fill(email);
   await page.getByLabel('Пароль',{exact:true}).fill(password);
   await page.getByRole('button',{name:'Войти',exact:true}).click();
   await expect(page.locator('#page-title')).toHaveText('Главная');
   await use(page);
 }
});
export {expect};
export const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true});
export async function visit(page:Page,hash:string,title:string){
 await page.goto('/#'+hash); await expect(page.locator('#page-title')).toHaveText(title);
}
export async function fit(page:Page){
 await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy();
}
