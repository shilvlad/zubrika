import {test,expect,type Page} from '@playwright/test';

const topic={id:'topic-1',parent_id:null,code:'early-modern',name:'Новое время',description:null,directly_linked:true};
const card={card_id:'card-1',knowledge_item_id:'item-1',direction:'event_to_year',front:'В каком году состоялось первое кругосветное плавание?',back:'1519–1522 гг.',explanation:'Экспедиция Магеллана и Элькано завершилась в 1522 году.',semantic_revision:1,version:0,due:true,favorite:false,excluded:false,category:'new'};
const question={id:'question-1',prompt:'В каком году началась Реформация в Германии?',options:['1517','1492','1521','1648'],direction:'event_to_year'};
const feedback={...question,selected_index:1,correct_index:0,correct:false,explanation:'В 1517 году Мартин Лютер выступил с 95 тезисами.',knowledge_item_id:'item-2'};
const deck={id:'deck-1',name:'История Нового времени',subject:'История',grade:7,card_count:2,publication_status:null};
const shared={id:'shared-1',name:'Исторические даты',subject:'История',grade:7,count:12,likes:5,liked:false};
const roles={permissions:{'reports.view':'Просмотр жалоб','content.import':'Проверка и импорт материалов'},roles:[{code:'admin',name:'Администратор',permissions:[],system:true},{code:'moderator',name:'Модератор',permissions:['reports.view'],system:true}]};
type Theme='light'|'dark';
async function mock(page:Page,theme:Theme,mode:'guest'|'student'|'admin'='student'){
 await page.emulateMedia({colorScheme:theme,reducedMotion:'reduce'});
 const admin=mode==='admin';
 const unexpected:string[]=[];
 const session=(m:string,answered=0)=>({id:m+'-session',mode:m,status:answered===10?'completed':'active',kind:'event',subject:'history',grade:7,topic:null,version:answered,answered,total:m==='exam'?10:null,question:answered===10?null:question,feedback:m==='training'&&answered?feedback:null,score:answered===10?4:null,correct:answered===10?8:null,result:answered===10?Array.from({length:10},(_,i)=>({...feedback,id:'result-'+i,correct:i<8,selected_index:i<8?0:1})):null});
 let examAnswered=0;
 await page.route('**/api/v1/**',async route=>{
  const url=new URL(route.request().url()),p=url.pathname.replace('/api/v1',''),method=route.request().method();
  let data:unknown;let status=200;
  if(p==='/health')data={status:'ok',database:'ok',schema_revision:'0016',version:'visual-fixture'};
  else if(p==='/auth/config')data={enabled:true,test_email:true};
  else if(p==='/profile'&&method==='GET'){
   if(mode==='guest'){status=401;data={detail:'Authentication required'};}
   else data={email:'visual@example.com',display_name:'Алекс',current_grade:7,theme,timezone:'Europe/Moscow',daily_review_limit:20,require_card_rating:true,honor_exclusions:false,is_admin:admin,roles:admin?['admin']:[],permissions:[]};
  }
  else if(p==='/catalog/subjects')data=[{code:'history',name:'История',description:null}];
  else if(p==='/catalog/topics')data={curriculum:{code:'visual',version:'1',name:'Учебная программа'},topics:[topic]};
  else if(p==='/learning/today')data={overdue:2,error:1,changed:0,due:3,new:12,later_today:2,future:5,favorites:3,reviewed_today:4,daily_limit:20,available_now:16,date:'2026-11-25',timezone:'Europe/Moscow'};
  else if(p==='/learning/cards')data=[card];
  else if(p==='/assessment/active')data=null;
  else if(p==='/assessment/start'&&method==='POST'){const m=route.request().postDataJSON().mode;examAnswered=0;data=session(m);}
  else if(p==='/assessment/sessions/training-session/answer'&&method==='POST')data=session('training',1);
  else if(p==='/assessment/sessions/exam-session/answer'&&method==='POST')data=session('exam',++examAnswered);
  else if(p==='/assessment/statistics')data={materials:20,learned:6,modes:{training:{total:10,correct:8},exam:{total:10,correct:8}},weak_topics:[{topic:'Новое время',total:5,errors:2}],exams:[],mistakes:[]};
  else if(p==='/assessment/knowledge-map')data={errors:2,topics:[{...topic,materials:20,reviewed:6,tested:10,correct:8,errors:2,due:3}]};
  else if(p==='/users/collections'||p==='/users/plans')data=[];
  else if(p==='/users/exclusions')data={total:0,items:[]};
  else if(p==='/personal/decks')data=[deck];
  else if(p==='/personal/decks/deck-1/cards')data=[{id:'personal-card',front:'Начало Реформации',back:'1517',explanation:'95 тезисов',options:['1492','1521','1648'],revision:1,version:0,due:true}];
  else if(p==='/personal/decks/deck-1/rounds')data=[];
  else if(p==='/community/decks')data=[shared];
  else if(p==='/admin/rbac')data=roles;
  else if(p==='/admin/monitoring')data={status:'unavailable'};
  else if(p==='/technical/database')data={database_size_bytes:10485760};
  else if(['/admin/imports','/admin/rbac/audit','/admin/community','/admin/question-reports','/admin/accounts','/admin/content/subjects'].includes(p))data=[];
  else {unexpected.push(method+' '+p);status=501;data={detail:'Missing visual fixture'};}
  await route.fulfill({status,json:data});
 });
 return unexpected;
}
async function snap(page:Page,name:string,unexpected:string[]){
 await page.evaluate(async()=>{await document.fonts.ready;window.scrollTo(0,0);});
 await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 await expect(page.getByRole('alert')).toHaveCount(0);
 expect(unexpected,'Unmocked API requests').toEqual([]);
 await expect(page).toHaveScreenshot(name+'.png');
 expect(unexpected,'Unmocked API requests').toEqual([]);
}
const button=(p:Page,name:string)=>p.getByRole('button',{name,exact:true});
async function go(page:Page,hash:string,title:string){
 await page.goto('/#'+hash);await expect(page.locator('#page-title')).toHaveText(title);
}
for(const theme of ['light','dark'] as const){
 test(theme+' auth',async({page})=>{
  const errors=await mock(page,theme,'guest');
  await page.goto('/');await expect(button(page,'Войти')).toBeVisible();
  await snap(page,theme+'-login',errors);
  await page.getByRole('link',{name:'Создать аккаунт',exact:true}).click();await expect(button(page,'Зарегистрироваться')).toBeVisible();
  await snap(page,theme+'-register',errors);
 });
 test(theme+' dashboard and profile',async({page})=>{
  const errors=await mock(page,theme);
  await go(page,'home','Главная');await expect(page.getByText('4 / 20',{exact:true})).toBeVisible();
  await expect(page.locator('.plan-topics input')).toHaveCount(1);
  await snap(page,theme+'-home',errors);
  await go(page,'profile','Профиль');await expect(page.getByLabel('Псевдоним')).toHaveValue('Алекс');
  await snap(page,theme+'-profile',errors);
 });
 test(theme+' study',async({page})=>{
  const errors=await mock(page,theme);
  await go(page,'study','Заучивание');await expect(page.getByText('Сегодня · 2026-11-25')).toBeVisible();
  await button(page,'Начать заучивание').click();await expect(page.getByRole('button',{name:/^Вопрос: /})).toBeVisible();
  await snap(page,theme+'-study-front',errors);
  await page.getByRole('button',{name:/^Вопрос: /}).click();await expect(button(page,'Хорошо')).toBeVisible();
  await snap(page,theme+'-study-back',errors);
 });
 test(theme+' training',async({page})=>{
  const errors=await mock(page,theme);
  await go(page,'training','Тренировка');await button(page,'Начать тренировку').click();
  await expect(page.locator('.test-option')).toHaveCount(4);await snap(page,theme+'-training-question',errors);
  await page.locator('.test-option').nth(1).click();await expect(page.getByText(/^Правильный ответ:/)).toBeVisible();
  await snap(page,theme+'-training-feedback',errors);
 });
 test(theme+' exam',async({page})=>{
  const errors=await mock(page,theme);
  await go(page,'exam','Контрольная');await button(page,'Начать контрольную (10 вопросов)').click();
  await expect(page.locator('.test-option')).toHaveCount(4);await snap(page,theme+'-exam-question',errors);
  for(let i=0;i<10;i++){await expect(page.getByLabel('Выполнено вопросов')).toHaveAttribute('value',String(i));await page.locator('.test-option').first().click();}
  await expect(page.getByRole('heading',{name:'Оценка: 4',exact:true})).toBeVisible();
  await snap(page,theme+'-exam-result',errors);
 });
 test(theme+' decks and community',async({page})=>{
  const errors=await mock(page,theme);
  await go(page,'decks','Мои наборы');await expect(page.getByRole('heading',{name:deck.name,exact:true})).toBeVisible();
  await snap(page,theme+'-decks',errors);
  await button(page,'Открыть набор').click();await expect(page.locator('.deck-metrics')).toBeVisible();
  await snap(page,theme+'-deck-detail',errors);
  await go(page,'community','Библиотека сообщества');await expect(page.getByText(shared.name,{exact:true})).toBeVisible();
  await snap(page,theme+'-community',errors);
 });
 test(theme+' progress',async({page})=>{
  const errors=await mock(page,theme);
  await go(page,'progress','Прогресс');await expect(page.getByText('Материалов с прогрессом: 6 из 20')).toBeVisible();
  await snap(page,theme+'-progress',errors);
 });
 test(theme+' admin and RBAC',async({page})=>{
  const errors=await mock(page,theme,'admin');
  await go(page,'admin','Управление');await expect(page.getByRole('heading',{name:'Пользователи',exact:true})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Редактор официального контента',exact:true})).toBeVisible();
  await snap(page,theme+'-admin',errors);
  await go(page,'rbac','Роли и права доступа');await expect(page.getByText('Администратор (admin)',{exact:true})).toBeVisible();
  await snap(page,theme+'-rbac',errors);
 });
}
