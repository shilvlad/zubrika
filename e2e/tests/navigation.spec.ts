import {test,expect,button,visit,fit} from './fixtures';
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
