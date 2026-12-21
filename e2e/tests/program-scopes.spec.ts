import {test, expect, button, visit, remote} from './fixtures';

test.skip(remote, 'Only isolated local or CI database');

test('Профиль программы разделяет темы, карточки и раунд', async ({student: page}) => {
  const block = [{code:'basic', name:'Базовая программа'}, {code:'advanced', name:'Углублённая программа'}];
  // The CI baseline intentionally seeds only History. Other published subjects here are fixtures.
  await page.route('**/api/v1/catalog/subjects',route=>route.fulfill({json:[
    {code:'history',name:'История',description:null},
    {code:'mathematics',name:'Математика',description:null},
  ]}));
  await page.route('**/api/v1/catalog/scopes?*', async route => {
    const params = new URL(route.request().url()).searchParams;
    await route.fulfill({json:params.get('subject')==='mathematics'&&params.get('grade')==='7'?block:block.slice(0,1)});
  });
  // Supply an optional programme only to the client test; real scope isolation is tested against PostgreSQL.
  await page.route('**/api/v1/catalog/topics?*', async route => {
    if(new URL(route.request().url()).searchParams.get('scope')!=='advanced')return route.continue();
    await route.fulfill({json:{curriculum:{code:'ru-ooo',name:'ФОП',version:'2026-08-19'},topics:[
      {id:'topic-fixture',parent_id:null,code:'advanced-test',name:'Углублённая тема',directly_linked:true},
    ]}});
  });
  await page.route('**/api/v1/learning/cards?*', async route => {
    if(new URL(route.request().url()).searchParams.get('scope')!=='advanced')return route.continue();
    await route.fulfill({json:[{card_id:'card',knowledge_item_id:'item',direction:'forward',front:'Углублённая карточка',
      back:'Ответ',explanation:'',semantic_revision:1,version:0,due:true,favorite:false,category:'new',excluded:false}]});
  });

  await page.reload();
  await visit(page,'study','Заучивание');
  await expect(page.getByRole('combobox',{name:'Предмет'}).locator('option[value=mathematics]')).toHaveCount(1);
  const program = page.getByRole('combobox',{name:'Программа'});
  await expect(program).toHaveCount(0);
  await page.getByRole('combobox',{name:'Предмет'}).selectOption('mathematics');
  await page.getByRole('combobox',{name:'Класс'}).selectOption('7');
  await expect(program).toHaveValue('basic');
  await program.selectOption('advanced');
  await page.getByRole('combobox',{name:'Тема',exact:true}).selectOption('advanced-test');
  const cards = page.waitForRequest(req=>req.url().includes('/learning/cards?'));
  await button(page,'Начать заучивание').click();
  expect(new URL((await cards).url()).searchParams.get('scope')).toBe('advanced');
  await expect(page.getByRole('button',{name:/^Вопрос: Углублённая карточка/})).toBeVisible();

  await visit(page,'training','Тренировка');
  await page.route('**/api/v1/assessment/start', route=>route.fulfill({status:409,json:{detail:{code:'insufficient_questions',available:0,required:1}}}));
  const round = page.waitForRequest(req=>req.url().endsWith('/assessment/start'));
  await button(page,'Начать тренировку').click();
  expect((await round).postDataJSON()).toMatchObject({scope:'advanced',subject:'mathematics',grade:7,topic:'advanced-test'});
  await page.getByRole('combobox',{name:'Класс'}).selectOption('6');
  await expect(program).toHaveCount(0);
  await expect(page.getByRole('combobox',{name:'Тема',exact:true})).toHaveValue('');
});
