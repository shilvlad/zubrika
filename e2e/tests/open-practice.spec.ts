import {test, expect, visit, remote, fit} from './fixtures';

test.skip(remote, 'Only isolated local or CI database');

test('Открытая практика следует за программой и не собирает ответы', async ({student:page})=>{
  const choices=[{code:'basic',name:'Базовая программа'},{code:'advanced',name:'Углублённая программа',open_practice_only:true}];
  // The CI baseline intentionally seeds only History. Other published subjects here are fixtures.
  await page.route('**/api/v1/catalog/subjects',route=>route.fulfill({json:[
    {code:'history',name:'История',description:null},
    {code:'physics',name:'Физика',description:null},
  ]}));
  await page.route('**/api/v1/catalog/scopes?*',route=>{
    const params=new URL(route.request().url()).searchParams;
    return route.fulfill({json:params.get('subject')==='physics'&&params.get('grade')==='7'&&params.get('include_open_practice')==='true'?choices:choices.slice(0,1)});
  });
  const practiceRequests:string[]=[];
  await page.route('**/api/v1/catalog/open-practice?*',route=>{
    const request=route.request(), params=new URL(request.url()).searchParams;
    practiceRequests.push(request.method());
    if(params.get('subject')!=='physics'||params.get('grade')!=='7')return route.fulfill({json:[]});
    const scope=params.get('scope')!;
    return route.fulfill({json:[{id:'sample-'+scope,version:1,subject:'physics',grade:7,scope,
      kind:scope==='advanced'?'lab':'written',verification:scope==='advanced'?'teacher-observation':'rubric',
      prompt:scope==='advanced'?'Измерь длину линейкой':'Прочитай шкалу прибора',rubric:['Запиши результат с единицами'],
      automatic_check:false,source:{url:'https://fgosreestr.edsoo.ru/educational-program/33',section:'154.6.4.1',curriculum_version:'2026-08-19'}}]});
  });
  await page.reload();
  await visit(page,'training','Тренировка');
  await expect(page.getByRole('combobox',{name:'Предмет'}).locator('option[value=physics]')).toHaveCount(1);
  const panel=page.getByRole('region',{name:'Открытые задания'});
  await expect(panel.getByText('Пока нет утверждённых открытых заданий.')).toBeVisible();
  await page.getByRole('combobox',{name:'Предмет'}).selectOption('physics');
  await expect(panel.getByText('Прочитай шкалу прибора')).toBeVisible();
  await page.getByRole('combobox',{name:'Программа'}).selectOption('advanced');
  await expect(panel.getByText('Измерь длину линейкой')).toBeVisible();
  await expect(panel.getByText('Прочитай шкалу прибора')).toHaveCount(0);
  await expect(panel.getByText('Проверяет учитель')).toBeVisible();
  await expect(page.getByRole('button',{name:'Начать тренировку',exact:true})).toBeDisabled();
  await panel.getByText('Критерии проверки',{exact:true}).click();
  await expect(panel.getByText('Запиши результат с единицами')).toBeVisible();
  await expect(panel.getByRole('link',{name:'ФОП, п. 154.6.4.1'})).toHaveAttribute('href','https://fgosreestr.edsoo.ru/educational-program/33');
  await expect(panel.getByRole('textbox')).toHaveCount(0);
  await expect(panel.getByRole('button',{name:/отправить|оценка|выполнено/i})).toHaveCount(0);
  await fit(page);
  await page.getByRole('combobox',{name:'Класс'}).selectOption('6');
  await expect(panel.getByText('Пока нет утверждённых открытых заданий.')).toBeVisible();
  await expect(panel.getByText('Измерь длину линейкой')).toHaveCount(0);
  await visit(page,'exam','Контрольная');
  await expect(panel).toHaveCount(0);
  expect(practiceRequests.length).toBeGreaterThanOrEqual(4);
  expect(practiceRequests.every(method=>method==='GET')).toBe(true);
});
