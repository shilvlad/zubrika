import {test,expect,button,visit,request,createUser,adminPage,section} from './fixtures';
import {remote} from './fixtures';
test.skip(remote,'Only isolated local or CI database');
import {randomUUID} from 'node:crypto';
test('Изоляция двух аккаунтов: личный набор и план недоступны чужому пользователю',async({student:owner,browser})=>{
 const name='E2E private '+randomUUID();
 const deck=await request(owner,'/personal/decks','POST',{name,subject:'History',grade:7});
 const plan=await request(owner,'/users/plans','POST',{name,subject:'history',grade:7,topics:['ci-root'],exam_date:new Date(Date.now()+7*86400000).toISOString().slice(0,10)});
 const context=await browser.newContext({baseURL:process.env.E2E_BASE_URL||'http://127.0.0.1:18080'});try{
 const other=await context.newPage();await createUser(other);
 await visit(other,'decks','Мои наборы');
 await expect(other.getByText(name,{exact:true})).toHaveCount(0);
 await request(other,'/personal/decks/'+deck.id+'/cards','GET',undefined,404);
 await request(other,'/users/plans/'+plan.id+'/summary','GET',undefined,404);
 }finally{await context.close();}
});
test('RBAC: администратор назначает роль, ученик не получает полномочий администратора',async({page,browser})=>{
 await adminPage(page);await visit(page,'admin','Управление');
 await expect(page.getByRole('heading',{name:'Пользователи',exact:true})).toBeVisible();
 const context=await browser.newContext({baseURL:process.env.E2E_BASE_URL||'http://127.0.0.1:18080'});try{
 const other=await context.newPage();const email=await createUser(other);
 await request(other,'/admin/rbac','GET',undefined,403);
 await button(page,'Роли и права доступа (RBAC)').click();
 await expect(page.locator('#page-title')).toHaveText('Роли и права доступа');
 const role='e2e_'+randomUUID().replace(/-/g,'').slice(0,16);
 const form=page.locator('form').filter({has:page.getByRole('heading',{name:'Новая роль',exact:true})});
 await form.getByLabel('Код',{exact:true}).fill(role);await form.getByLabel('Название',{exact:true}).fill(role);
 await form.getByLabel('Просмотр жалоб',{exact:true}).check();
 await button(page,'Сохранить роль').click();
 const assignment=section(page,'Назначение ролей');
 await assignment.getByLabel('Email пользователя').fill(email);await assignment.getByRole('button',{name:'Найти',exact:true}).click();
 await assignment.getByLabel(role,{exact:true}).check();page.once('dialog',d=>d.accept());await button(page,'Сохранить назначение').click();
 await expect(page.getByText('Роли назначены.',{exact:true})).toBeVisible();
 await expect.poll(async()=> (await request(other,'/profile')).permissions).toContain('reports.view');
 await request(other,'/admin/rbac','GET',undefined,403);
 await assignment.getByLabel(role,{exact:true}).uncheck();page.once('dialog',d=>d.accept());await button(page,'Сохранить назначение').click();
 await expect(page.getByText('Роли назначены.',{exact:true})).toBeVisible();
 await expect.poll(async()=> (await request(other,'/profile')).permissions).not.toContain('reports.view');
 await request(page,'/admin/rbac/roles/'+role,'DELETE');
 }finally{await context.close();}
});
test('Сообщество: отправка на модерацию, одобрение, лайк и независимая копия',async({student:owner,browser})=>{
 const name='E2E shared '+randomUUID();
 const deck=await request(owner,'/personal/decks','POST',{name,subject:'History',grade:7});
 await request(owner,'/personal/decks/'+deck.id+'/cards','POST',{front:'E2E question',back:'E2E answer',options:['A','B','C']});
 await visit(owner,'decks','Мои наборы');
 await owner.locator('.deck-tile').filter({hasText:name}).getByRole('button',{name:'Открыть набор'}).click();
 await button(owner,'Настройки').click();
 owner.once('dialog',d=>d.accept());await button(owner,'Отправить на модерацию').click();
 await expect(owner.getByText('Отправлено на модерацию.',{exact:true})).toBeVisible();
 const ctx=await browser.newContext({baseURL:process.env.E2E_BASE_URL||'http://127.0.0.1:18080'});const otherCtx=await browser.newContext({baseURL:process.env.E2E_BASE_URL||'http://127.0.0.1:18080'});try{
 const admin=await ctx.newPage();await adminPage(admin);await visit(admin,'admin','Управление');
 const other=await otherCtx.newPage();await createUser(other);await visit(other,'community','Библиотека сообщества');
 await other.getByLabel('Поиск',{exact:true}).fill(name);await button(other,'Найти').click();
 const pending=await request(admin,'/admin/community');const record=pending.find((x:any)=>x.snapshot.name===name);expect(record).toBeTruthy();
 await request(other,'/community/decks/'+record.id,'GET',undefined,404);
 const row=section(admin,'Модерация наборов сообщества').locator('article').filter({has:admin.getByRole('heading',{name,exact:true})});
 const approved=admin.waitForResponse(r=>r.url().endsWith('/admin/community/'+record.id)&&r.request().method()==='PUT');
 admin.once('dialog',d=>d.accept('E2E approved'));await row.getByRole('button',{name:'Одобрить',exact:true}).click();
 const decision=await approved;expect(decision.status()).toBe(200);expect((await decision.json()).status).toBe('approved');
 await expect(row).toHaveCount(0);
 await request(other,'/community/decks/'+record.id);
 await button(other,'Найти').click();
 const shared=other.locator('article').filter({hasText:name});
 await expect(shared).toBeVisible();
 await shared.getByRole('button',{name:'♡ 0',exact:true}).click();
 await expect(shared.getByRole('button',{name:'♥ 1',exact:true})).toBeVisible();
 await shared.getByRole('button',{name:'♥ 1',exact:true}).click();
 await expect(shared.getByRole('button',{name:'♡ 0',exact:true})).toBeVisible();
 await shared.getByRole('button',{name:'В мои наборы',exact:true}).click();
 await expect(other.getByText('Независимая копия создана.',{exact:true})).toBeVisible();
 owner.once('dialog',d=>d.accept());await button(owner,'Отозвать').click();
 await expect(owner.getByText('Публикация отозвана.',{exact:true})).toBeVisible();
 await request(other,'/community/decks/'+record.id,'GET',undefined,404);
 await visit(other,'decks','Мои наборы');await expect(other.getByRole('heading',{name,exact:true})).toBeVisible();
 }finally{await ctx.close();await otherCtx.close();}
});
test('Редактор контента: создание черновика, изменение, ревизии и покрытие',async({page})=>{
 await adminPage(page);await visit(page,'admin','Управление');
 const panel=section(page,'Редактор официального контента');
 const name='E2E draft '+randomUUID();
 await panel.getByLabel('Название',{exact:true}).fill(name);
 await panel.getByLabel('Описание',{exact:true}).fill('E2E synthetic description');
 await panel.getByLabel('Год (отрицательный до н. э.)').fill('1701');
 await panel.getByRole('combobox',{name:/^Статус/}).selectOption('draft');
 await panel.getByLabel('Код темы',{exact:true}).fill('ci-child');
 await panel.getByLabel('Код существующего источника').fill('ci-source');
 await panel.getByLabel('Раздел / страницы источника').fill('E2E page');
 await panel.getByLabel('Причина изменения').fill('E2E create');
 await button(page,'Сохранить материал').click();
 await expect(panel.getByText('Материал сохранён.',{exact:true})).toBeVisible();
 await panel.getByLabel('Поиск',{exact:true}).fill(name);
 await panel.getByRole('button',{name:'Найти',exact:true}).click();
 const row=panel.locator('article').filter({has:page.getByText(name,{exact:true})});
 await row.getByRole('button',{name:'Редактировать',exact:true}).click();
 await expect(panel.getByLabel('Название',{exact:true})).toHaveValue(name);
 await panel.getByLabel('Описание',{exact:true}).fill('E2E edited description');
 await panel.getByLabel('Причина изменения').fill('E2E edit');
 await button(page,'Сохранить материал').click();
 await expect(panel.getByText('Материал сохранён.',{exact:true})).toBeVisible();
 await row.getByRole('button',{name:'Ревизии',exact:true}).click();
 const rev=panel.getByRole('heading',{name:'Ревизии: '+name,exact:true}).locator('..');
 await expect(rev).toBeVisible();await rev.locator('summary').first().click();
 await expect(rev.getByText('E2E edit',{exact:true})).toBeVisible();
 await button(page,'Проверить выбранный класс и предмет').click();
 await expect(panel.getByText(/Материалов: .* · Вопросов:/).first()).toBeVisible();
});
