import {test,expect,button,visit,fit,adminPage,request,remote} from './fixtures';
test('@smoke Навигация и доступность основных разделов',async({student:page})=>{
 const mobile=page.getByRole('navigation',{name:'Мобильная навигация'});
 if(await mobile.isVisible()){
   await mobile.getByRole('button',{name:'Наборы',exact:true}).click();
   await expect(page.locator('#page-title')).toHaveText('Мои наборы');
   await button(page,'Сообщество').click();
   await expect(page.locator('#page-title')).toHaveText('Библиотека сообщества');
   await fit(page);
   await mobile.getByRole('button',{name:'Тесты',exact:true}).click();
   await expect(page.locator('#page-title')).toHaveText('Тренировка');
   // No mutation: use hash navigation if a pre-existing active training hides tabs.
   if(await button(page,'Контрольная').isVisible()) await button(page,'Контрольная').click();
   else await visit(page,'exam','Контрольная');
   await expect(page.locator('#page-title')).toHaveText('Контрольная');
 }else{
   await visit(page,'decks','Мои наборы');
   await button(page,'Сообщество').click();
   await expect(page.locator('#page-title')).toHaveText('Библиотека сообщества');
 }
 for(const [hash,title] of [['home','Главная'],['study','Заучивание'],['progress','Прогресс'],['profile','Профиль']]){
   await visit(page,hash,title);await fit(page);
 }
});
test('@smoke Ученик не видит админку',async({student:page})=>{
 await page.goto('/#admin');
 await expect(page.locator('#page-title')).toHaveText('Главная');
});

test('Мобильная админка: доступ к управлению и RBAC через интерфейс',async({page})=>{
 test.skip(remote,'Only isolated local or CI database');
 await page.setViewportSize({width:390,height:844});
 await adminPage(page);
 const access=page.getByRole('button',{name:'Открыть управление',exact:true});
 await expect(access).toBeVisible();
 await access.click();
 await expect(page.locator('#page-title')).toHaveText('Управление');
 await expect(page.getByRole('heading',{name:'Пользователи',exact:true})).toBeVisible();
 await fit(page);
 await page.locator('.mobile-admin-switch').getByRole('button',{name:'Роли и права',exact:true}).click();
 await expect(page.locator('#page-title')).toHaveText('Роли и права доступа');
 await fit(page);
 await access.click();
 await expect(page.locator('#page-title')).toHaveText('Управление');
});
test('Мобильная админка: ученик не видит кнопку управления и не получает доступ к API',async({student:page})=>{
 await page.setViewportSize({width:390,height:844});
 await expect(page.getByRole('button',{name:'Открыть управление',exact:true})).toHaveCount(0);
 await page.goto('/#rbac');
 await expect(page.locator('#page-title')).toHaveText('Главная');
 await request(page,'/admin/accounts/statistics','GET',undefined,403);
});

test('Администратор видит фактическую версию релиза',async({page})=>{
 test.skip(remote,'Only isolated local or CI database');
 await adminPage(page);
 const health=await request(page,'/health');
 await visit(page,'admin','Управление');
 await expect(page.getByTestId('release-version')).toHaveText(health.version.slice(0,12));
 if(health.version.length>12){await page.getByText('Полный SHA',{exact:true}).click();await expect(page.getByTestId('release-sha')).toHaveText(health.version);}
 await button(page,'Обновить версию').click();
 await expect(page.getByTestId('release-version')).toHaveText(health.version.slice(0,12));
 await fit(page);
});
