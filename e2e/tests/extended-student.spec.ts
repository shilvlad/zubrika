import {test,expect,button,visit,request,createUser,password,section} from './fixtures';
import {remote} from './fixtures';
test.skip(remote,'Only isolated local or CI database');
import {randomUUID} from 'node:crypto';
test('Регистрация через UI и подтверждение email',async({page})=>{
 const email='e2e-'+randomUUID()+'@example.com';
 await page.goto('/#home');await page.getByRole('link',{name:'Создать аккаунт',exact:true}).click();
 await page.getByLabel('Email',{exact:true}).fill(email);
 await page.getByLabel('Пароль',{exact:true}).fill(password);
 await expect(page.getByLabel('Псевдоним')).toHaveCount(0);
 await expect(page.getByRole('combobox',{name:/^Класс изучаемых материалов/})).toHaveCount(0);
 await button(page,'Зарегистрироваться').click();
 await expect(page.getByLabel('Тестовый код')).toHaveValue(/^[A-Za-z0-9_-]{43}$/);
 await button(page,'Подтвердить').click();
 await expect(page.getByText('Email подтверждён. Войдите в аккаунт.')).toBeVisible();
 await page.getByLabel('Пароль',{exact:true}).fill(password);
 await button(page,'Войти').click();
 await expect(page.locator('#page-title')).toHaveText('Главная');
 expect((await request(page,'/profile')).email).toBe(email);
});
test('Неверный пароль не создаёт сессию',async({page})=>{
 const email=await createUser(page);await request(page,'/auth/logout','POST',{});
 await page.goto('/#home');
 await page.getByLabel('Email',{exact:true}).fill(email);
 await page.getByLabel('Пароль',{exact:true}).fill('wrong-password-123');
 const failed=page.waitForResponse(r=>r.url().endsWith('/auth/login'));
 await button(page,'Войти').click();expect((await failed).status()).toBe(401);
 await expect(page.getByRole('alert')).toBeVisible();
 await request(page,'/profile','GET',undefined,401);
 await page.getByLabel('Пароль',{exact:true}).fill(password);
 await button(page,'Войти').click();await expect(page.locator('#page-title')).toHaveText('Главная');
});
test('Исключение и восстановление материала',async({student:page})=>{
 await visit(page,'profile','Профиль');
 await page.getByLabel('Учитывать исключённые материалы').check();
 await button(page,'Сохранить').click();
 await expect(page.getByText('Настройки сохранены.')).toBeVisible();
 await visit(page,'study','Заучивание');
 await page.locator('.study-setup').getByRole('combobox',{name:/^Режим/}).selectOption('all');
 await expect(page.locator('.daily-queue')).toBeVisible();
 await expect(page.locator('.topic-filter select')).toBeEnabled();
 const [loaded]=await Promise.all([
  page.waitForResponse(r=>r.url().includes('/learning/cards?')&&r.request().method()==='GET',{timeout:12000}),
  button(page,'Начать заучивание').click()
 ]);
 expect(loaded.status(),'Study cards HTTP status').toBe(200);
 expect((await loaded.json()).length).toBeGreaterThan(0);
 await expect(page.locator('.study-card')).toBeVisible();
 const excluded=page.waitForResponse(r=>r.url().includes('/users/exclusions/')&&r.request().method()==='PUT');
 await button(page,'Исключить из обучения').click();
 const response=await excluded;expect(response.ok()).toBeTruthy();
 const id=response.url().split('/').pop();
 const cards=await request(page,'/learning/cards?subject=history&grade=7&mode=all');
 expect(cards.some((c:any)=>c.knowledge_item_id===id)).toBe(false);
 await visit(page,'profile','Профиль');
 await button(page,'Найти / обновить').click();
 await expect(button(page,'Вернуть в обучение')).toHaveCount(1);
 await button(page,'Вернуть в обучение').click();
 await expect(button(page,'Вернуть в обучение')).toHaveCount(0);
 expect((await request(page,'/learning/cards?subject=history&grade=7&mode=all')).some((c:any)=>c.knowledge_item_id===id)).toBe(true);
});
test('Персональная подборка: добавление, запуск, удаление',async({student:page})=>{
 await visit(page,'study','Заучивание');
 page.once('dialog',d=>d.accept('E2E подборка'));await button(page,'Новая подборка').click();
 const selector=page.locator('.study-setup').getByRole('combobox',{name:/^Подборка/});
 await expect(selector.locator('option')).toHaveCount(2);
 await page.locator('.study-setup').getByRole('combobox',{name:/^Режим/}).selectOption('all');
 await button(page,'Начать заучивание').click();
 page.once('dialog',d=>d.accept('1'));await button(page,'В подборку').click();
 await expect.poll(async()=> (await request(page,'/users/collections'))[0]?.item_ids.length).toBe(1);
 await button(page,'← К настройкам').click();
 await selector.selectOption({label:'E2E подборка'});
 await button(page,'Начать заучивание').click();
 await expect(page.getByLabel('Прогресс раунда')).toHaveAttribute('max','1');
 await button(page,'Убрать из подборки').click();
 await expect.poll(async()=> (await request(page,'/users/collections'))[0]?.item_ids.length).toBe(0);
 await expect(button(page,'Удалить подборку')).toBeVisible();
 page.once('dialog',d=>d.accept());await button(page,'Удалить подборку').click();
 await expect.poll(async()=> (await request(page,'/users/collections')).length).toBe(0);
});
test('План подготовки: создание, расчёт, редактирование, пробная контрольная',async({student:page})=>{
 const panel=section(page,'Подготовка к контрольной');
 const date=new Date(Date.now()+7*86400000).toISOString().slice(0,10);
 await panel.getByLabel('Название',{exact:true}).fill('E2E план');
 await panel.getByLabel('Дата',{exact:true}).fill(date);
 await expect(panel.getByRole('checkbox').first()).toBeVisible();
 await panel.getByRole('checkbox').first().check();
 await button(page,'Сохранить план').click();
 const row=panel.locator('article').filter({hasText:'E2E план'});
 await expect(row).toBeVisible();
 await row.getByRole('button',{name:'План на день',exact:true}).click();
 await expect(row.getByText(/Доступна пробная контрольная/)).toBeVisible();
 await row.getByRole('button',{name:'Редактировать',exact:true}).click();
 await panel.getByLabel('Название',{exact:true}).fill('E2E изменённый план');
 await button(page,'Сохранить план').click();
 const updated=panel.locator('article').filter({hasText:'E2E изменённый план'});
 const [started]=await Promise.all([page.waitForResponse(r=>/\/users\/plans\/[^/]+\/exam$/.test(new URL(r.url()).pathname)&&r.request().method()==='POST',{timeout:12000}),updated.getByRole('button',{name:'Пробная контрольная',exact:true}).click()]);
 expect(started.status(),await started.text()).toBe(200);
 await expect(page.locator('#page-title')).toHaveText('Контрольная');
 await expect(page.locator('.test-option')).toHaveCount(4);
 page.once('dialog',d=>d.accept());await button(page,'Отменить контрольную').click();
 await expect(page.getByText('Раунд завершён без оценки.')).toBeVisible();
});
test('Дневная очередь FSRS: оценка учитывается один раз',async({student:page})=>{
 await visit(page,'study','Заучивание');
 const query='?subject=history&grade=7';
 const before=await request(page,'/learning/today'+query);
 await page.locator('.study-setup').getByRole('combobox',{name:/^Режим/}).selectOption('today');
 await button(page,'Начать заучивание').click();
 await page.getByRole('button',{name:/^Вопрос: /}).click();
 await button(page,'Хорошо').click();
 await expect.poll(async()=> (await request(page,'/learning/today'+query)).reviewed_today).toBe(before.reviewed_today+1);
 await button(page,'← К настройкам').click();
 await expect(page.getByText(new RegExp('Изучено сегодня: '+(before.reviewed_today+1)+' /'))).toBeVisible();
});
test('Сброс FSRS по теме с сохранением истории тестов',async({student:page})=>{
 await visit(page,'study','Заучивание');
 await page.locator('.study-setup').getByRole('combobox',{name:/^Режим/}).selectOption('all');
 await button(page,'Начать заучивание').click();await page.getByRole('button',{name:/^Вопрос: /}).click();
 await button(page,'Хорошо').click();await expect(button(page,'Назад')).toBeEnabled();
 await visit(page,'progress','Прогресс');
 const topic=page.locator('.filter-card').getByRole('combobox',{name:/^Тема/});
 await topic.selectOption('ci-root');
 const path='/assessment/statistics?subject=history&grade=7&topic=ci-root';
 const before=await request(page,path);expect(before.learned).toBeGreaterThan(0);
 page.once('dialog',d=>d.dismiss());await button(page,'Сбросить FSRS по теме').click();
 expect((await request(page,path)).learned).toBe(before.learned);
 page.once('dialog',d=>d.accept());await button(page,'Сбросить FSRS по теме').click();
 await expect.poll(async()=> (await request(page,path)).learned).toBe(0);
 expect((await request(page,path)).modes).toEqual(before.modes);
 await expect(page.getByText(/^Материалов с прогрессом: 0 из /)).toBeVisible();
});
test('Статистика и история завершённой контрольной',async({student:page})=>{
 await visit(page,'exam','Контрольная');await button(page,'Начать контрольную (10 вопросов)').click();
 for(let i=0;i<10;i++){
  await expect(page.getByLabel('Выполнено вопросов')).toHaveAttribute('value',String(i));
  await page.locator('.test-option').first().click();
 }
 await expect(page.getByRole('heading',{name:/^Оценка: /})).toBeVisible();
 await visit(page,'progress','Прогресс');
 await expect(page.getByText(/^Контрольные: .* \/ 10 верно$/)).toBeVisible();
 await button(page,'Результат').click();await expect(page.getByRole('heading',{name:/^Результат: /})).toBeVisible();
});

test('Уведомление о сохранении профиля исчезает по таймеру и при навигации',async({student:page})=>{
 await visit(page,'profile','Профиль');
 const notice=page.getByText('Настройки сохранены.',{exact:true});
 await button(page,'Сохранить').click();
 await expect(notice).toBeVisible();
 await expect(notice).toHaveCount(0,{timeout:6000});
 await button(page,'Сохранить').click();
 await expect(notice).toBeVisible();
 await visit(page,'home','Главная');
 await expect(notice).toHaveCount(0);
 await visit(page,'profile','Профиль');
 await expect(notice).toHaveCount(0);
 await button(page,'Сохранить').click();
 await expect(notice).toBeVisible();
});
test('Поздний ответ сохранения профиля не показывает сообщение на другой странице',async({student:page})=>{
 await visit(page,'profile','Профиль');
 let release!:()=>void;
 const gate=new Promise<void>(resolve=>{release=resolve;});
 const pattern='**/api/v1/profile';
 await page.route(pattern,async route=>{
  if(route.request().method()!=='PUT'){await route.continue();return;}
  await gate;
  await route.continue();
 });
 try{
  const sent=page.waitForRequest(r=>r.url().endsWith('/api/v1/profile')&&r.method()==='PUT');
  const response=page.waitForResponse(r=>r.url().endsWith('/api/v1/profile')&&r.request().method()==='PUT');
  await button(page,'Сохранить').click();
  await sent;
  await visit(page,'home','Главная');
  release();
  expect((await response).status()).toBe(200);
  await visit(page,'profile','Профиль');
  await expect(button(page,'Сохранить')).toBeEnabled();
  await expect(page.getByText('Настройки сохранены.',{exact:true})).toHaveCount(0);
 }finally{release();await page.unroute(pattern);}
});
