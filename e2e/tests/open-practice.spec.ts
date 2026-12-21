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

test('Материалы открытой практики: только связанные локальные файлы', async ({student:page})=>{
  const assets='/api/v1/catalog/open-practice/assets/';
  const pdf=assets+'worksheet-1914-1923.pdf';
  const svg=assets+'scaled-paper-spots.svg';
  const row={version:1,subject:'history',grade:10,scope:'basic',kind:'map',verification:'rubric',
    prompt:'Фикстура открытого задания',rubric:['Критерий'],automatic_check:false,
    source:{url:'https://fgosreestr.edsoo.ru/api/files/foop/34',section:'121.3.1.2.1',curriculum_version:'2026-08-19'}};
  await page.route('**/api/v1/catalog/open-practice?*',route=>route.fulfill({json:[
    {...row,id:'g10-history-practice-post-imperial-continental-map',attachments:[
      pdf,pdf,svg,pdf+'?q=1','https://outside.test/worksheet-1914-1923.pdf',
      assets+'../assets/worksheet-1914-1923.pdf',assets+'teacher-key.pdf',
    ]},
    {...row,id:'g7-physics-advanced-practice-content-pixel-grain-repeats',kind:'written',prompt:'Вторая фикстура',
      attachments:[svg]},
    {...row,id:'unknown',prompt:'Фикстура без разрешения',attachments:[pdf,svg]},
  ]}));
  await page.route('**'+pdf,route=>route.fulfill({body:'%PDF-1.7 fixture',contentType:'application/pdf',
    headers:{'Content-Disposition':'attachment; filename="worksheet-1914-1923.pdf"'}}));
  await visit(page,'training','Тренировка');
  const panel=page.getByRole('region',{name:'Открытые задания'});
  const pdfLink=panel.getByRole('link',{name:'Скачать ученический лист 1914/1923 (PDF)',exact:true});
  await expect(pdfLink).toHaveCount(1);
  await expect(pdfLink).toHaveAttribute('href',pdf);
  await expect(panel.getByRole('link',{name:'Источники карты и лицензия'})).toHaveAttribute('href',assets+'worksheet-1914-1923-attribution.txt');
  await expect(panel.getByRole('link',{name:'Скачать масштабную схему пятен (SVG)'})).toHaveAttribute('href',svg);
  await expect(panel.locator('a[download]')).toHaveCount(2);
  await expect(panel.locator('iframe, object, img, a[href*="outside.test"], a[href*="teacher-key"]')).toHaveCount(0);
  const event=page.waitForEvent('download');
  await pdfLink.click();
  expect((await event).suggestedFilename()).toBe('worksheet-1914-1923.pdf');
});

test('Одна контурная карта доступна только в задачах со своей привязкой', async ({student:page})=>{
  const world='/api/v1/catalog/open-practice/assets/world-map-worksheet.svg';
  const base={version:1,subject:'geography',grade:5,scope:'basic',kind:'map',verification:'rubric',
    rubric:['Критерий'],automatic_check:false,
    source:{url:'https://fgosreestr.edsoo.ru/api/files/foop/33',section:'152.8.3',curriculum_version:'2026-08-19'}};
  await page.route('**/api/v1/catalog/subjects',route=>route.fulfill({json:[
    {code:'history',name:'История',description:null},
    {code:'geography',name:'География',description:null},
  ]}));
  await page.route('**/api/v1/catalog/open-practice?*',route=>{
    const params=new URL(route.request().url()).searchParams;
    if(params.get('subject')!=='geography'||params.get('grade')!=='5')return route.fulfill({json:[]});
    return route.fulfill({json:[
    {...base,id:'g5-geography-practice-next-source-map-directions',prompt:'Направления',attachments:[world,world]},
    {...base,id:'g5-geography-practice-next-source-locate-continents',prompt:'Материки',attachments:[world]},
    {...base,id:'g5-geography-practice-not-allowlisted',prompt:'Без карты',attachments:[world]},
    ]});
  });
  await page.route('**'+world,route=>route.fulfill({body:'<svg xmlns="http://www.w3.org/2000/svg"/>',
    contentType:'image/svg+xml',headers:{'Content-Disposition':'attachment; filename="world-map-worksheet.svg"'}}));
  await page.reload();
  await visit(page,'training','Тренировка');
  await page.getByRole('combobox',{name:'Предмет'}).selectOption('geography');
  await page.getByRole('combobox',{name:'Класс'}).selectOption('5');
  const panel=page.getByRole('region',{name:'Открытые задания'});
  const maps=panel.getByRole('link',{name:'Скачать контурную карту мира (SVG)',exact:true});
  await expect(maps).toHaveCount(2);
  await expect(panel.locator('a[download]')).toHaveCount(2);
  const event=page.waitForEvent('download');
  await maps.last().click();
  expect((await event).suggestedFilename()).toBe('world-map-worksheet.svg');
});
