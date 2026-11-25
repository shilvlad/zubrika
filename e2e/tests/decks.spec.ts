import {test,expect,button,visit,fit} from './fixtures';
import {remote} from './fixtures';
test.skip(remote,'Only isolated local or CI database');
test('Личный набор: создание, карточка, заучивание, настройки, удаление',async({student:page})=>{
 await visit(page,'decks','Мои наборы');
 await button(page,'+ Создать').click();
 await page.getByLabel('Название',{exact:true}).fill('E2E набор');
 await button(page,'Сохранить').click();
 await expect(page.getByRole('heading',{name:'E2E набор',exact:true})).toBeVisible();
 await button(page,'Карточки').click();
 await button(page,'+ Добавить').click();
 await page.getByLabel('Вопрос',{exact:true}).fill('Тестовый вопрос');
 await page.getByLabel('Ответ',{exact:true}).fill('Тестовый ответ');
 await page.getByText('Настройки тестового вопроса',{exact:true}).click();
 await page.getByLabel('Неправильные варианты — по одному на строку').fill('Один\nДва\nТри');
 await button(page,'Сохранить').click();
 await expect(page.getByText('Тестовый вопрос',{exact:true})).toBeVisible();
 await button(page,'Обзор').click();
 await page.getByRole('button',{name:/^Заучивание Все карточки/}).click();
 await page.locator('.personal-flip').click();
 await expect(page.locator('.personal-flip')).toContainText('Тестовый ответ');
 await button(page,'Хорошо').click();
 await expect(button(page,'Настройки')).toBeVisible();
 await button(page,'Настройки').click();
 await fit(page);
 page.once('dialog',d=>d.accept());await button(page,'Удалить набор').click();
 await expect(button(page,'+ Создать')).toBeVisible();
 await expect(page.getByText('E2E набор',{exact:true})).toHaveCount(0);
});

test('Личные наборы: прямой переход после полной перезагрузки',async({student:page})=>{
 const {request}=await import('./fixtures');
 const deck=await request(page,'/personal/decks','POST',{name:'E2E deep link',subject:'История',grade:7});
 try{
  await page.goto('/#decks');await page.reload();
  await expect(page.getByRole('heading',{name:'E2E deep link',exact:true})).toBeVisible();
 }finally{await request(page,'/personal/decks/'+deck.id,'DELETE');}
});
