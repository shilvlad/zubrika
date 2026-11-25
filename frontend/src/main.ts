import { createApp, h, onMounted, ref, watch } from "vue";
import "./style.css";

interface Profile { is_admin:boolean; timezone:string; daily_review_limit:number; email: string; display_name: string; current_grade: number; theme: "light" | "dark" | "system" }
interface Health { status: string; database: string; version: string; schema_revision: string }
interface Subject {code:string;name:string;description:string|null}
interface Topic {id:string;parent_id:string|null;code:string;name:string;description:string|null;directly_linked:boolean}
interface Catalog {curriculum:{code:string;version:string;name:string}|null;topics:Topic[]}
interface ImportJob {id:string;file_checksum:string;import_mode:string;status:string;counts:Record<string,number>;error:string|null;created_at:string}
interface StudyCard {card_id:string;knowledge_item_id:string;direction:string;front:string;back:string;explanation:string;semantic_revision:number;version:number;due:boolean;favorite:boolean;category:string}
interface HostMetrics {status:"ok"|"stale"|"unavailable";sampled_at?:number;cpu_percent?:number|null;cores?:number;memory_total?:number;memory_available?:number;swap_total?:number;swap_free?:number;disk_total?:number;disk_available?:number;load?:number[];uptime_seconds?:number}
type StudyMode="today"|"all"|"due"|"favorites";
interface DailyQueue {error:number;changed:number;due:number;new:number;later_today:number;future:number;favorites:number;reviewed_today:number;daily_limit:number;available_now:number;date:string;timezone:string}
type TestMode="training"|"exam";
interface Question {id:string;prompt:string;options:string[];direction:string}
interface Feedback extends Question {selected_index:number;correct_index:number;correct:boolean;explanation:string;knowledge_item_id:string}
interface TestSession {id:string;mode:TestMode;status:"active"|"completed"|"abandoned";subject:string;grade:number;topic:string|null;version:number;answered:number;total:number|null;question:Question|null;feedback:Feedback|null;score:number|null;correct?:number;result:Feedback[]|null}
interface Statistics {materials:number;learned:number;modes:Record<TestMode,{total:number;correct:number}>;weak_topics:{topic:string;total:number;errors:number}[];exams:{id:string;score:number;finished_at:string}[];mistakes:(Feedback&{answered_at:string})[]}
type Mode = "login" | "register" | "verify";
async function api<T>(path: string, method = "GET", body?: object): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    method, credentials: "same-origin", cache: "no-store",
    headers: body ? {"Content-Type": "application/json"} : {},
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) {
    const message: Record<number, string> = {400:"Некорректный или просроченный код.",401:"Проверьте email, пароль и подтверждение почты.",403:"Действие недоступно.",409:"Аккаунт уже существует.",422:"Проверьте введённые данные. В DEV используйте email @example.com.",429:"Слишком много попыток. Повторите позже."};
    if(path.startsWith("/assessment/")&&response.status===409){
      const detail=await response.json().catch(()=>null);
      if(detail?.detail?.code==="insufficient_questions")throw new Error("Недостаточно вопросов: доступно "+detail.detail.available+", нужно "+detail.detail.required+". Выберите более широкую тему.");
      throw new Error("Состояние раунда изменилось. Возобновите его.");
    }
    throw new Error(message[response.status] ?? "Не удалось выполнить запрос.");
  }
  return response.json() as Promise<T>;
}

createApp({
  setup() {
    const enabled = ref(false), ready = ref(false), busy = ref(false);
    const health = ref<Health | null>(null), profile = ref<Profile | null>(null);
    const mode = ref<Mode>("login"), email = ref(""), password = ref(""), name = ref(""), grade = ref(7);
    const timezone=ref("Europe/Moscow"), dailyLimit=ref(20);
    const theme = ref<Profile["theme"]>("system"), token = ref(""), message = ref(""), error = ref("");
    const subjects = ref<Subject[]>([]), selectedSubject = ref("history"), catalogGrade = ref(7);
    const catalog = ref<Catalog|null>(null), catalogError = ref(""), catalogLoading = ref(false);
    let catalogRequest = 0;
    async function loadCatalog() {
      const request = ++catalogRequest;
      catalogLoading.value = true; catalogError.value = ""; catalog.value = null;
      try {
        const list = await api<Subject[]>("/catalog/subjects");
        if (request !== catalogRequest) return;
        subjects.value = list;
        if (!list.some(s=>s.code===selectedSubject.value)) selectedSubject.value = list[0]?.code ?? "";
        const result = selectedSubject.value ? await api<Catalog>("/catalog/topics?subject="+encodeURIComponent(selectedSubject.value)+"&grade="+catalogGrade.value) : null;
        if (request === catalogRequest) catalog.value = result;
      } catch { if (request === catalogRequest) catalogError.value = "Не удалось загрузить каталог."; }
      finally { if (request === catalogRequest) catalogLoading.value = false; }
    }
    watch(()=>profile.value?.email, (value)=>{ if(value){catalogGrade.value=profile.value?.current_grade??7;void loadCatalog();}else{++catalogRequest;subjects.value=[];catalog.value=null;} });
    watch([selectedSubject,catalogGrade],()=>{if(profile.value)void loadCatalog();});
    function topicRows(items: Topic[]) {
      const children = new Map<string|null,Topic[]>();
      for(const item of items){const siblings=children.get(item.parent_id)??[];siblings.push(item);children.set(item.parent_id,siblings);}
      const stack=(children.get(null)??[]).slice().reverse().map(t=>({t,depth:0}));
      const rows: {t:Topic;depth:number}[]=[];
      while(stack.length){const row=stack.pop()!;rows.push(row);for(const child of (children.get(row.t.id)??[]).slice().reverse())stack.push({t:child,depth:row.depth+1});}
      return rows.map(({t,depth})=>h("li",{key:t.id,style:{paddingInlineStart:(Math.min(depth,8)*14)+"px"}},[h("strong",t.name),t.description?h("p",{class:"hint"},t.description):null]));
    }
    const importFile=ref<File|null>(null), publish=ref(false), preview=ref<ImportJob|null>(null), result=ref<ImportJob|null>(null);
    const history=ref<ImportJob[]>([]), importing=ref(false), importError=ref("");
    let generation=0;
    function resetImport(){generation++;preview.value=null;result.value=null;importError.value="";importing.value=false;}
    async function loadHistory(){const g=generation;try{const rows=await api<ImportJob[]>("/admin/imports");if(g===generation&&profile.value?.is_admin)history.value=rows;}catch{if(g===generation)importError.value="Не удалось загрузить журнал.";}}
    watch(()=>profile.value?.is_admin,value=>{resetImport();importFile.value=null;history.value=[];publish.value=false;if(value)void loadHistory();});
    async function runImport(mode:"dry-run"|"upsert"){
      const file=importFile.value, prior=preview.value,g=generation;
      if(!file||importing.value||(mode==="upsert"&&!prior))return;
      importing.value=true;importError.value="";
      try{
        const r=await fetch("/api/v1/admin/imports/"+mode+"?allow_publish="+publish.value+(mode==="upsert"?"&preview_id="+encodeURIComponent(prior!.id):""),{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/zip"},body:file,signal:AbortSignal.timeout(180000)});
        if(!r.ok)throw new Error(r.status===409?"Повторите предварительную проверку.":r.status===413?"Архив слишком большой.":"Ошибка запроса. Проверьте журнал перед повтором.");
        const job=await r.json() as ImportJob;
        if(g!==generation)return;
        result.value=job;preview.value=mode==="dry-run"&&job.status==="success"?job:null;
        if(mode==="upsert"&&job.status==="success"){void loadCatalog();void loadDbSize();void loadQueue();}
        await loadHistory();
      }catch(e){if(g===generation){importError.value=e instanceof Error?e.message:"Ошибка импорта.";preview.value=null;}}
      finally{if(g===generation)importing.value=false;}
    }
    const hostMetrics=ref<HostMetrics|null>(null);
    let monitorRequest=0;
    async function loadMonitoring(){
      const request=++monitorRequest;
      if(!profile.value?.is_admin){hostMetrics.value=null;return;}
      try{const data=await api<HostMetrics>("/admin/monitoring");if(request===monitorRequest&&profile.value?.is_admin)hostMetrics.value=data;}
      catch{if(request===monitorRequest)hostMetrics.value={status:"unavailable"};}
    }
    watch(()=>profile.value?.is_admin,()=>{hostMetrics.value=null;void loadMonitoring();});
    const gib=(v:number)=>(v/1073741824).toLocaleString("ru-RU",{maximumFractionDigits:2})+" ГиБ";
    function metric(label:string,percent:number|null,detail:string){
      return h("article",{class:"host-metric"},[h("p",[h("strong",label),h("span",detail)]),
        percent===null?h("p",{class:"hint"},"Ожидание второго замера"):h("progress",{max:100,value:Math.max(0,Math.min(100,percent)),class:percent>=90?"critical":percent>=80?"warning":"normal","aria-label":label})]);
    }
    function hostPanel(){
      const m=hostMetrics.value;
      if(!m||m.status!=="ok")return h("p",{class:"hint"},m?.status==="stale"?"Данные мониторинга устарели.":"Метрики хоста пока недоступны.");
      const mem=m.memory_total!-m.memory_available!, disk=m.disk_total!-m.disk_available!,swap=m.swap_total!-m.swap_free!;
      return h("article",{class:"host-panel"},[
        h("h3","Ресурсы VPS"),
        metric("CPU",m.cpu_percent??null,(m.cpu_percent??"—")+"% · "+m.cores+" vCPU"),
        metric("RAM",100*mem/m.memory_total!,gib(mem)+" / "+gib(m.memory_total!)),
        metric("Диск /",100*disk/m.disk_total!,gib(disk)+" / "+gib(m.disk_total!)),
        m.swap_total?metric("Swap",100*swap/m.swap_total,gib(swap)+" / "+gib(m.swap_total)):h("p",{class:"hint"},"Swap не настроен"),
        h("p","Load average: "+m.load!.map(x=>x.toFixed(2)).join(" / ")),
        h("p","Uptime: "+Math.floor(m.uptime_seconds!/86400)+" д. "+Math.floor(m.uptime_seconds!%86400/3600)+" ч."),
        h("p",{class:"hint"},"Замер: "+new Date(m.sampled_at!*1000).toLocaleString("ru-RU")+" · CPU за интервал сбора; диск — занято и зарезервировано.")
      ]);
    }
    const dbSize=ref<number|null>(null), studyTopic=ref(""), studyMode=ref<StudyMode>("today"), studyCards=ref<StudyCard[]>([]), studyIndex=ref(0), flipped=ref(false), studyBusy=ref(false), studyError=ref(""), studyStarted=ref(false), studyNotice=ref("");
    const dailyQueue=ref<DailyQueue|null>(null), queueError=ref("");
    let queueRequest=0, studyGeneration=0, reviewRequest="", pendingRating=0;
    function studyFilter(){return "subject="+encodeURIComponent(selectedSubject.value)+"&grade="+catalogGrade.value+(studyTopic.value?"&topic="+encodeURIComponent(studyTopic.value):"");}
    async function loadQueue(){
      const id=++queueRequest;
      dailyQueue.value=null;queueError.value="";
      if(!profile.value||!selectedSubject.value)return;
      try{const q=await api<DailyQueue>("/learning/today?"+studyFilter());if(id===queueRequest&&profile.value)dailyQueue.value=q;}
      catch{if(id===queueRequest)queueError.value="Не удалось загрузить дневную очередь.";}
    }
    async function toggleFavorite(){
      const card=studyCards.value[studyIndex.value],g=studyGeneration;
      if(!card||studyBusy.value)return;
      studyBusy.value=true;studyError.value="";
      try{
        const r=await api<{favorite:boolean}>("/learning/favorites/"+encodeURIComponent(card.knowledge_item_id),"PUT",{favorite:!card.favorite,subject:selectedSubject.value,grade:catalogGrade.value});
        if(g!==studyGeneration)return;
        card.favorite=r.favorite;
        if(studyMode.value==="favorites"&&!r.favorite){studyCards.value.splice(studyIndex.value,1);flipped.value=false;reviewRequest="";pendingRating=0;}
        void loadQueue();
      }catch{if(g===studyGeneration)studyError.value="Не удалось изменить избранное.";}
      finally{if(g===studyGeneration)studyBusy.value=false;}
    }
    function clearStudy(){studyGeneration++;studyCards.value=[];studyIndex.value=0;flipped.value=false;studyStarted.value=false;studyBusy.value=false;studyError.value="";studyNotice.value="";reviewRequest="";pendingRating=0;}
    watch([selectedSubject,catalogGrade],()=>{studyTopic.value="";clearStudy();});
    watch([studyTopic,studyMode],clearStudy);
    watch([selectedSubject,catalogGrade,studyTopic,()=>profile.value?.email,()=>profile.value?.timezone,()=>profile.value?.daily_review_limit],()=>void loadQueue());
    watch(()=>profile.value?.email,()=>{clearStudy();dbSize.value=null;if(profile.value)void loadDbSize();});
    async function loadDbSize(){try{dbSize.value=(await api<{database_size_bytes:number}>("/technical/database")).database_size_bytes;}catch{dbSize.value=null;}}
    async function startStudy(){
      clearStudy();const g=studyGeneration;studyBusy.value=true;
      try{
        const rows=await api<StudyCard[]>("/learning/cards?subject="+encodeURIComponent(selectedSubject.value)+"&grade="+catalogGrade.value+"&mode="+studyMode.value+(studyTopic.value?"&topic="+encodeURIComponent(studyTopic.value):""));
        if(g!==studyGeneration)return;
        studyCards.value=rows;studyStarted.value=true;
      }catch(e){if(g===studyGeneration)studyError.value=e instanceof Error?e.message:"Ошибка загрузки";}
      finally{if(g===studyGeneration)studyBusy.value=false;}
    }
    async function rateCard(rating:number){
      const card=studyCards.value[studyIndex.value],g=studyGeneration;
      if(!card||!flipped.value||studyBusy.value)return;
      studyBusy.value=true;studyError.value="";
      if(!reviewRequest){reviewRequest=crypto.randomUUID();pendingRating=rating;}
      if(pendingRating!==rating){studyBusy.value=false;studyError.value="Повторите прежнюю оценку.";return;}
      try{
        const r=await api<{next_review_at:string}>("/learning/review","POST",{request_id:reviewRequest,knowledge_item_id:card.knowledge_item_id,card_id:card.card_id,direction:card.direction,semantic_revision:card.semantic_revision,version:card.version,rating,subject:selectedSubject.value,grade:catalogGrade.value,topic:studyTopic.value||null});
        if(g!==studyGeneration)return;
        studyNotice.value="Следующее повторение: "+new Date(r.next_review_at).toLocaleString("ru-RU");
        studyIndex.value++;flipped.value=false;reviewRequest="";pendingRating=0;void loadQueue();
      }catch(e){if(g===studyGeneration)studyError.value="Не удалось сохранить ответ. Повторите ту же оценку или начните заново.";}
      finally{if(g===studyGeneration)studyBusy.value=false;}
    }
    const testMode=ref<TestMode>("training"),testSession=ref<TestSession|null>(null),testBusy=ref(false),testError=ref(""),stats=ref<Statistics|null>(null),statsError=ref("");
    let testGeneration=0,statsGeneration=0;
    function resetTest(){testGeneration++;testSession.value=null;testBusy.value=false;testError.value="";}
    async function loadStats(){
      const g=++statsGeneration;stats.value=null;statsError.value="";
      if(!profile.value||!selectedSubject.value)return;
      try{const r=await api<Statistics>("/assessment/statistics?subject="+encodeURIComponent(selectedSubject.value)+"&grade="+catalogGrade.value);if(g===statsGeneration&&profile.value)stats.value=r;}
      catch{if(g===statsGeneration)statsError.value="Не удалось загрузить статистику.";}
    }
    async function testAction(action:()=>Promise<TestSession|null>){
      if(testBusy.value)return;
      const g=testGeneration;testBusy.value=true;testError.value="";
      try{const r=await action();if(g!==testGeneration)return;testSession.value=r;void loadStats();void loadQueue();}
      catch(e){if(g===testGeneration)testError.value=e instanceof Error?e.message:"Ошибка тестирования.";}
      finally{if(g===testGeneration)testBusy.value=false;}
    }
    function resumeTest(){void testAction(()=>api<TestSession|null>("/assessment/active?mode="+testMode.value));}
    function startTest(){void testAction(()=>api<TestSession>("/assessment/start","POST",{mode:testMode.value,subject:selectedSubject.value,grade:catalogGrade.value,topic:studyTopic.value||null}));}
    function answerTest(index:number){const s=testSession.value;if(s?.question&&!s.feedback)void testAction(()=>api<TestSession>("/assessment/sessions/"+s.id+"/answer","POST",{question_id:s.question!.id,selected_index:index,version:s.version}));}
    function nextTest(){const s=testSession.value;if(s)void testAction(()=>api<TestSession>("/assessment/sessions/"+s.id+"/next","POST",{version:s.version}));}
    function abandonTest(){const s=testSession.value;if(s&&window.confirm("Завершить текущий раунд? Незаконченная контрольная не оценивается."))void testAction(()=>api<TestSession>("/assessment/sessions/"+s.id+"/abandon","POST",{}));}
    function feedbackView(q:Feedback){return h("article",{class:"test-feedback"},[h("strong",{class:q.correct?"ok":"error"},q.correct?"Верно":"Неверно"),h("p",q.prompt),h("p","Ваш ответ: "+q.options[q.selected_index]),h("p","Правильный ответ: "+q.options[q.correct_index]),h("p",q.explanation)]);}
    function testPanel(){
      const s=testSession.value;
      return h("section",{class:"assessment"},[
        h("h2","Тестирование"),
        h("label",["Режим",h("select",{value:testMode.value,disabled:testBusy.value,onChange:(e:Event)=>testMode.value=(e.target as HTMLSelectElement).value as TestMode},[h("option",{value:"training"},"Тренировка"),h("option",{value:"exam"},"Контрольная работа")])]),
        h("p",{class:"hint"},"Предмет, класс и тема берутся из выбранных выше настроек. Активный раунд сохраняет исходный фильтр."),
        h("button",{type:"button",disabled:testBusy.value||s?.status==="active",onClick:startTest},testMode.value==="exam"?"Начать контрольную (10 вопросов)":"Начать тренировку"),
        h("button",{type:"button",disabled:testBusy.value,onClick:resumeTest},"Найти / возобновить активный раунд"),
        testError.value?h("p",{class:"error",role:"alert"},testError.value):null,
        s?.status==="active"?h("article",{class:"test-question"},[
          h("p",{class:"hint"},s.subject+" · "+s.grade+" класс"+(s.topic?" · "+s.topic:"")),
          h("p",{class:"hint"},s.mode==="exam"?"Вопрос "+(s.answered+1)+" из 10":"Тренировка без оценки"),
          s.feedback?feedbackView(s.feedback):s.question?[h("h3",s.question.prompt),...s.question.options.map((option,i)=>h("button",{type:"button",class:"test-option",disabled:testBusy.value,onClick:()=>answerTest(i)},option))]:null,
          s.feedback?h("button",{type:"button",disabled:testBusy.value,onClick:nextTest},"Следующий вопрос"):null,
          h("button",{type:"button",disabled:testBusy.value,onClick:abandonTest},s.mode==="exam"?"Отменить контрольную":"Завершить тренировку")
        ]):s?.status==="completed"?h("article",{class:"test-question"},[h("h3","Оценка: "+s.score),h("p","Правильных ответов: "+s.correct+" из 10"),...(s.result??[]).map(feedbackView)]):s?.status==="abandoned"?h("p","Раунд завершён без оценки."):null
      ]);
    }
    function statsPanel(){
      const s=stats.value;
      return h("section",{class:"assessment"},[h("h2","Моя статистика"),h("button",{type:"button",onClick:()=>void loadStats()},"Обновить статистику"),
        statsError.value?h("p",{class:"error"},statsError.value):null,
        s?[h("p","Материалов с прогрессом: "+s.learned+" из "+s.materials),
          ...(["training","exam"] as TestMode[]).map(m=>h("p",(m==="training"?"Тренировка":"Контрольные")+": "+s.modes[m].correct+" / "+s.modes[m].total+" верно")),
          h("h3","Темы с ошибками"),s.weak_topics.length?h("ul",s.weak_topics.map(t=>h("li",t.topic+": "+t.errors+" ошибок из "+t.total+" ответов"))):h("p",{class:"hint"},"Ошибок пока нет."),
          h("h3","Последние контрольные"),...s.exams.map(e=>h("p",[new Date(e.finished_at).toLocaleString("ru-RU")+" · оценка "+e.score+" ",h("button",{type:"button",disabled:testBusy.value,onClick:()=>{resetTest();void testAction(()=>api<TestSession>("/assessment/sessions/"+e.id));}},"Результат")])),
          h("details",[h("summary","Последние ошибки"),...s.mistakes.map(feedbackView)])
        ]:null]);
    }
    watch(testMode,()=>{resetTest();resumeTest();});
    watch(()=>profile.value?.email,()=>{resetTest();if(profile.value)resumeTest();});
    watch([selectedSubject,catalogGrade,()=>profile.value?.email],()=>void loadStats());
    watch(theme, value => document.documentElement.dataset.theme = value, {immediate: true});
    function setProfile(value: Profile) {
      profile.value = value;
      name.value = value.display_name; grade.value = value.current_grade; theme.value = value.theme;timezone.value=value.timezone;dailyLimit.value=value.daily_review_limit;
    }
    async function refresh() {
      try {
        health.value = await api<Health>("/health");
        enabled.value = (await api<{enabled:boolean}>("/auth/config")).enabled;
        if (enabled.value) {
          try { setProfile(await api<Profile>("/profile")); } catch { profile.value = null; }
        }
      } catch { error.value = "Не удалось подключиться к сервису."; }
      finally { ready.value = true; }
    }
    onMounted(refresh);
    async function act(action: () => Promise<void>) {
      busy.value = true; error.value = ""; message.value = "";
      try { await action(); } catch (e) { error.value = e instanceof Error ? e.message : "Ошибка запроса."; }
      finally { busy.value = false; }
    }
    function switchMode(value: Mode) { mode.value = value; error.value = ""; message.value = ""; }
    const submit = () => act(async () => {
      if (mode.value === "register") {
        const result = await api<{test_verification_token:string}>("/auth/register", "POST", {email:email.value,password:password.value,display_name:name.value,current_grade:grade.value});
        token.value = result.test_verification_token; password.value = ""; mode.value = "verify";
        message.value = "Тестовый код получен. Подтвердите email.";
      } else if (mode.value === "verify") {
        await api("/auth/verify", "POST", {token:token.value});
        token.value = ""; mode.value = "login"; message.value = "Email подтверждён. Войдите в аккаунт.";
      } else {
        await api("/auth/login", "POST", {email:email.value,password:password.value});
        password.value = ""; setProfile(await api<Profile>("/profile"));
      }
    });
    const field = (label: string, value: typeof email, attrs: Record<string,unknown> = {}) => h("label", [label,h("input",{...attrs,value:value.value,onInput:(e:Event)=>value.value=(e.target as HTMLInputElement).value})]);
    const gradeField = () => h("label",["Ваш класс",h("select",{value:grade.value,onChange:(e:Event)=>grade.value=Number((e.target as HTMLSelectElement).value)},Array.from({length:7},(_,i)=>h("option",{value:i+5},String(i+5))))]);
    const button = (label:string, action:()=>void) => h("button",{type:"button",disabled:busy.value,onClick:action},label);
    return () => h("main",[
      h("header",[h("p",{class:"eyebrow"},"ОБРАЗОВАТЕЛЬНАЯ ПЛАТФОРМА · DEV"),h("h1","Zubrika"),h("p","Учись в своём темпе.")]),
      !ready.value ? h("p","Загрузка…") : !enabled.value ? h("div",{class:"notice"},[h("h2","Готовим личный кабинет"),h("p","Регистрация пока не активирована для этого окружения.")]) :
      profile.value ? h("form",{onSubmit:(e:Event)=>{e.preventDefault();void act(async()=>{setProfile(await api<Profile>("/profile","PUT",{display_name:name.value,current_grade:grade.value,theme:theme.value,timezone:timezone.value,daily_review_limit:dailyLimit.value}));message.value="Настройки сохранены.";});}},[
        h("h2","Личный кабинет"),h("p",profile.value.email),field("Псевдоним",name,{required:true,maxlength:60}),gradeField(),
        h("label",["Тема",h("select",{value:theme.value,onChange:(e:Event)=>theme.value=(e.target as HTMLSelectElement).value as Profile["theme"]},[h("option",{value:"system"},"Системная"),h("option",{value:"light"},"Светлая"),h("option",{value:"dark"},"Тёмная")])]),
        field("Часовой пояс (IANA)",timezone,{required:true,maxlength:64,placeholder:"Europe/Moscow"}),
        h("label",["Дневная цель (материалов)",h("input",{type:"number",min:5,max:100,required:true,value:dailyLimit.value,onInput:(e:Event)=>dailyLimit.value=Number((e.target as HTMLInputElement).value)})]),
        h("p",{class:"hint"},"Цель ограничивает новые материалы; необходимые повторения доступны всегда."),
        h("p",{class:"hint"},"Выбранный класс помогает подобрать материалы, но не ограничивает доступ."),
        h("button",{disabled:busy.value,type:"submit"},"Сохранить"),button("Выйти",()=>{void act(async()=>{await api("/auth/logout","POST",{});profile.value=null;mode.value="login";theme.value="system";});})
      ]) : h("form",{onSubmit:(e:Event)=>{e.preventDefault();void submit();}},[
        h("h2",mode.value==="register"?"Создать аккаунт":mode.value==="verify"?"Подтвердить email":"Войти"),
        mode.value==="verify" ? field("Тестовый код",token,{required:true,autocomplete:"off"}) : [
          field("Email",email,{type:"email",required:true,autocomplete:"email"}),
          field("Пароль",password,{type:"password",required:true,minlength:12,maxlength:128,autocomplete:mode.value==="register"?"new-password":"current-password"}),
          mode.value==="register" ? [field("Псевдоним",name,{required:true,maxlength:60}),gradeField()] : null
        ],
        h("button",{type:"submit",disabled:busy.value},mode.value==="register"?"Зарегистрироваться":mode.value==="verify"?"Подтвердить":"Войти"),
        button(mode.value==="login"?"Создать аккаунт":"Вернуться ко входу",()=>switchMode(mode.value==="login"?"register":"login")),
        h("p",{class:"hint"},"Закрытый тестовый режим. Используйте вымышленные email вида student@example.com и отдельный тестовый пароль.")
      ]),
      error.value?h("p",{role:"alert",class:"error"},error.value):null,
      message.value?h("p",{role:"status",class:"ok"},message.value):null,
      profile.value ? h("section",{class:"catalog"},[
        h("h2","Учебные материалы"),
        h("label",["Предмет",h("select",{value:selectedSubject.value,onChange:(e:Event)=>selectedSubject.value=(e.target as HTMLSelectElement).value},subjects.value.map(s=>h("option",{value:s.code},s.name)))]),
        h("label",["Класс для обучения",h("select",{value:catalogGrade.value,onChange:(e:Event)=>catalogGrade.value=Number((e.target as HTMLSelectElement).value)},Array.from({length:7},(_,i)=>h("option",{value:i+5},String(i+5))))]),
        catalogLoading.value?h("p","Загрузка тем…"):catalogError.value?h("p",{role:"alert"},catalogError.value):catalog.value?.topics.length?h("ul",{class:"topic-list"},topicRows(catalog.value.topics)):h("p",{class:"hint"},"Учебные темы ещё не опубликованы. Каталог будет наполнен после проверки программы и импорта."),
        catalog.value?.curriculum?h("p",{class:"hint"},catalog.value.curriculum.name+" · "+catalog.value.curriculum.version):null
      ]):null,
      profile.value?h("section",{class:"study"},[
        h("h2","Заучивание"),
        h("label",["Тема",h("select",{value:studyTopic.value,disabled:studyBusy.value,onChange:(e:Event)=>studyTopic.value=(e.target as HTMLSelectElement).value},[h("option",{value:""},"Все темы"),...(catalog.value?.topics??[]).map(t=>h("option",{value:t.code},t.name))])]),
        h("label",["Режим",h("select",{value:studyMode.value,disabled:studyBusy.value,onChange:(e:Event)=>studyMode.value=(e.target as HTMLSelectElement).value as StudyMode},[h("option",{value:"today"},"Повторить сегодня"),h("option",{value:"due"},"Все доступные сейчас"),h("option",{value:"all"},"Все материалы"),h("option",{value:"favorites"},"Избранное")])]),
        dailyQueue.value?h("article",{class:"daily-queue"},[
          h("h3","Сегодня · "+dailyQueue.value.date),
          h("p","Повторить: "+(dailyQueue.value.due+dailyQueue.value.changed+dailyQueue.value.error)+" · Новых всего: "+dailyQueue.value.new+" · Позже сегодня: "+dailyQueue.value.later_today),
          h("p","Изучено сегодня: "+dailyQueue.value.reviewed_today+" / "+dailyQueue.value.daily_limit+" · Доступно сейчас по плану: "+dailyQueue.value.available_now),
          h("p","Избранное: "+dailyQueue.value.favorites)
        ]):queueError.value?h("p",{class:"error"},queueError.value):null,
        h("button",{type:"button",disabled:studyBusy.value,onClick:()=>{void loadQueue();void startStudy();}},studyStarted.value?"Начать заново":"Начать заучивание"),
        studyError.value?h("p",{role:"alert",class:"error"},studyError.value):null,
        studyStarted.value&&studyIndex.value<studyCards.value.length?h("article",{class:"study-card"},[
          h("p",{class:"hint"},(studyIndex.value+1)+" из "+studyCards.value.length),
          h("button",{type:"button",class:"favorite-button",disabled:studyBusy.value||!!reviewRequest,"aria-pressed":studyCards.value[studyIndex.value].favorite,onClick:()=>void toggleFavorite()},studyCards.value[studyIndex.value].favorite?"★ В избранном":"☆ В избранное"),
          h("p",{class:"hint"},flipped.value?"Ответ":"Вопрос"),
          h("h3",flipped.value?studyCards.value[studyIndex.value].back:studyCards.value[studyIndex.value].front),
          flipped.value?h("p",studyCards.value[studyIndex.value].explanation):null,
          !flipped.value?h("button",{type:"button",onClick:()=>flipped.value=true},"Показать ответ"):h("div",{class:"study-ratings"},["Не помню","Трудно","Хорошо","Легко"].map((label,i)=>h("button",{type:"button",disabled:studyBusy.value||!!reviewRequest&&pendingRating!==i+1,onClick:()=>void rateCard(i+1)},label)))
        ]):studyStarted.value?h("p",studyCards.value.length?"Раунд завершён.":"Нет доступных карточек."):null,
        studyNotice.value?h("p",{role:"status",class:"hint"},studyNotice.value):null
      ]):null,
      profile.value?testPanel():null,
      profile.value?statsPanel():null,
      profile.value?.is_admin?h("section",{class:"admin-import"},[
        h("h2","Управление учебным контентом"),
        h("p",{class:"hint"},"ZIP до 2 МиБ; manifest.json и CSV в корне архива. Проверка не изменяет учебные материалы."),
        h("label",["ZIP-архив",h("input",{type:"file",accept:".zip,application/zip",disabled:importing.value,onChange:(e:Event)=>{resetImport();const file=(e.target as HTMLInputElement).files?.[0]??null;importFile.value=file&&file.size<=2*1024*1024?file:null;if(file&&!importFile.value)importError.value="Архив превышает 2 МиБ.";}})]),
        h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:publish.value,disabled:importing.value,onChange:(e:Event)=>{resetImport();publish.value=(e.target as HTMLInputElement).checked;}}),"Разрешить публикацию и изменение опубликованных материалов"]),
        h("button",{type:"button",disabled:!importFile.value||importing.value,onClick:()=>void runImport("dry-run")},"Проверить данные"),
        h("button",{type:"button",disabled:!preview.value||importing.value,onClick:()=>{if(window.confirm("Применить проверенный архив к базе?"))void runImport("upsert");}},"Выполнить импорт"),
        importing.value?h("p",{role:"status"},"Обработка архива…"):null,
        importError.value?h("p",{role:"alert",class:"error"},importError.value):null,
        result.value?h("article",{class:"import-report"},[h("h3",result.value.status==="success"?"Успешно":"Импорт отклонён"),h("p",result.value.import_mode==="dry-run"?"Предварительная проверка":"Запись в базу"),result.value.error?h("p",{class:"error"},result.value.error):null,h("p","Добавлено: "+(result.value.counts.inserted??0)+" · Обновлено: "+(result.value.counts.updated??0)+" · Без изменений: "+(result.value.counts.unchanged??0)),h("p",{class:"hint"},"Счётчики включают справочники и связи.")]):null,
        h("h3","Последние импорты"),h("button",{type:"button",disabled:importing.value,onClick:()=>void loadHistory()},"Обновить журнал"),
        h("ul",{class:"import-history"},history.value.map(j=>h("li",{key:j.id},[h("strong",j.import_mode==="dry-run"?"Проверка":"Импорт"),h("p",new Date(j.created_at).toLocaleString("ru-RU")+" · "+(j.status==="success"?"Успешно":"Ошибка")),h("p",{class:"hint"},"SHA-256: "+j.file_checksum.slice(0,12)+"…"),j.error?h("p",{class:"error"},j.error):null])))
      ]):null,
      h("details",[h("summary","Технический статус"),h("section",[
        h("div",["Backend",h("strong",health.value?.status??"—")]),
        h("div",["PostgreSQL",h("strong",health.value?.database??"—")]),
        profile.value?h("div",["Размер БД",h("strong",dbSize.value===null?"—":(dbSize.value/1048576).toLocaleString("ru-RU",{maximumFractionDigits:2})+" МиБ")]):null,
        h("div",["Схема БД",h("code",health.value?.schema_revision??"—")]),
        h("div",["Версия",h("code",health.value?.version?.slice(0,12)??"—")])
      ]),profile.value?.is_admin?hostPanel():null,button("Обновить статус",()=>{void refresh();if(profile.value)void loadDbSize();if(profile.value?.is_admin)void loadMonitoring();})])
    ]);
  },
}).mount("#app");
