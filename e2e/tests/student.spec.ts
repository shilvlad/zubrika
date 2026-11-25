import {test,expect,button,visit,fit} from './fixtures';
import {remote} from './fixtures';
test.skip(remote,'Only isolated local or CI database');
test('Профиль: смена темы, сохранение после reload, выход',async({student:page})=>{
 await visit(page,'profile','Профиль');
 await page.getByLabel('Псевдоним').fill('E2E профиль');
 await page.locator('form').getByRole('combobox',{name:/^Тема/}).selectOption('dark');
 await button(page,'Сохранить').click();
 await expect(page.getByText('Настройки сохранены.',{exact:true})).toBeVisible();
 await page.reload();
 await expect(page.getByLabel('Псевдоним')).toHaveValue('E2E профиль');
 await expect(page.locator('form').getByRole('combobox',{name:/^Тема/})).toHaveValue('dark');
 await fit(page); await button(page,'Выйти').click();
 await expect(button(page,'Войти')).toBeVisible();
});
test('Заучивание: переворот, оценка, возврат и пауза',async({student:page})=>{
 await visit(page,'study','Заучивание');
 await page.locator('.study-setup').getByRole('combobox',{name:/^Режим/}).selectOption('all');
 await button(page,'Начать заучивание').click();
 await page.getByRole('button',{name:/^Вопрос: /}).click();
 await expect(page.getByRole('button',{name:/^Ответ: /})).toBeVisible();
 const reviewed=page.waitForResponse(r=>r.url().includes('/learning/review')&&r.request().method()==='POST');
 await button(page,'Хорошо').click();expect((await reviewed).ok()).toBeTruthy();
 await button(page,'Назад').click();
 await page.getByRole('button',{name:/^Вопрос: /}).click();
 await expect(button(page,'Уже оценена · далее')).toBeVisible();
 await button(page,'← К настройкам').click();
 await button(page,'Продолжить').click();
 await expect(page.getByRole('button',{name:/^Ответ: /})).toBeVisible();
 await fit(page);
});
test('Тренировка: четыре ответа, обратная связь, следующий вопрос',async({student:page})=>{
 await visit(page,'training','Тренировка');
 await button(page,'Начать тренировку').click();
 await expect(page.locator('.test-option')).toHaveCount(4);
 await page.locator('.test-option').first().click();
 await expect(page.getByText(/^Правильный ответ:/)).toBeVisible();
 await button(page,'Следующий вопрос →').click();
 await expect(page.locator('.test-option')).toHaveCount(4);
 page.once('dialog',d=>d.accept());await button(page,'Завершить тренировку').click();
 await expect(page.getByText('Раунд завершён без оценки.')).toBeVisible();
});
test('Контрольная: 10 вопросов, перезагрузка, оценка только в конце',async({student:page})=>{
 await visit(page,'exam','Контрольная');
 await button(page,'Начать контрольную (10 вопросов)').click();
 for(let i=0;i<10;i++){
   await expect(page.getByLabel('Выполнено вопросов')).toHaveAttribute('value',String(i));
   await expect(page.locator('.test-option')).toHaveCount(4);
   await expect(page.getByRole('heading',{name:/^Оценка:/})).toHaveCount(0);
   await page.locator('.test-option').first().click();
   if(i===3){await expect(page.getByLabel('Выполнено вопросов')).toHaveAttribute('value','4');await page.reload();}
 }
 await expect(page.getByRole('heading',{name:/^Оценка: [2-5]$/})).toBeVisible();
 await expect(page.getByText(/Правильных ответов: .* из 10/)).toBeVisible();
});
