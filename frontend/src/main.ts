import { createApp, h, onMounted, onUnmounted, nextTick, ref, watch } from "vue";
import "./style.css";
import {practiceAttachments, worksheetAttribution} from "./practice-attachments";

interface RoleDef {code:string;name:string;permissions:string[];system:boolean}
interface RoleConfig {permissions:Record<string,string>;roles:RoleDef[]}
interface RoleAccount {email:string;status:string;roles:string[]}
interface AuditEntry {id:string;actor_id:string|null;action:string;target:string;details:object;created_at:string}
interface ExcludedMaterial {id:string;title:string;description:string;status:string}
interface Profile { honor_exclusions:boolean;roles:string[];permissions:string[];require_card_rating:boolean; is_admin:boolean; timezone:string; daily_review_limit:number; email: string; display_name: string; current_grade: number; theme: "light" | "dark" | "system" }
interface Health { status: string; database: string; version: string; schema_revision: string }
interface Subject {code:string;name:string;description:string|null}
interface Topic {id:string;parent_id:string|null;code:string;name:string;description:string|null;directly_linked:boolean}
interface ProgramScope {code:string;name:string;open_practice_only?:boolean}
const practiceKinds={written:"Письменное задание",proof:"Доказательство",map:"Работа с картой",field:"Полевая работа",lab:"Лабораторная работа",oral:"Устное задание"};
interface OpenPractice {id:string;version:number;subject:string;grade:number;scope:"basic"|"advanced";kind:keyof typeof practiceKinds;verification:"rubric"|"teacher-observation";prompt:string;rubric:string[];attachments?:unknown;automatic_check:false;source:{url:string;section:string;curriculum_version:string}}
interface Catalog {curriculum:{code:string;version:string;name:string}|null;topics:Topic[]}
interface ImportJob {id:string;file_checksum:string;import_mode:string;status:string;counts:Record<string,number>;error:string|null;created_at:string}
interface StudyCard {excluded:boolean;card_id:string;knowledge_item_id:string;direction:string;front:string;back:string;explanation:string;semantic_revision:number;version:number;due:boolean;favorite:boolean;category:string}
interface HostMetrics {status:"ok"|"stale"|"unavailable";sampled_at?:number;cpu_percent?:number|null;cores?:number;memory_total?:number;memory_available?:number;swap_total?:number;swap_free?:number;disk_total?:number;disk_available?:number;load?:number[];uptime_seconds?:number}
type StudyMode="today"|"all"|"due"|"favorites"|"difficult";
const kinds=[["all","Все типы"],["event","Исторические даты и события"],["term","Термины"],["person","Личности"],["phenomenon","Явления"],["period","Периоды"],["document","Документы"],["organization","Организации"],["cause_consequence","Причины и последствия"],["geography","География"]] as const;
type KnowledgeKind=typeof kinds[number][0];
interface KnowledgeTopic {id:string;parent_id:string|null;code:string;name:string;materials:number;reviewed:number;tested:number;correct:number;errors:number;due:number}
interface KnowledgeMap {topics:KnowledgeTopic[];errors:number}
interface DailyQueue {overdue:number;error:number;changed:number;due:number;new:number;later_today:number;future:number;favorites:number;reviewed_today:number;daily_limit:number;available_now:number;date:string;timezone:string}
type TestMode="training"|"exam";
interface Question {id:string;prompt:string;options:string[];direction:string;figure?:{src:string;alt:string}}
interface ReportRow {attempt_id:string;reason:string;comment:string;status:string;created_at:string;resolution:string|null;subject:string;grade:number;topic:string|null;mode:string;external_id:string;semantic_revision:number;current_revision:number;question:Question&{correct_index:number;explanation:string};selected_index:number}
interface ReportDraft {open:boolean;reason:string;comment:string;busy:boolean;sent:boolean;error:string}
interface Feedback extends Question {selected_index:number;correct_index:number;correct:boolean;explanation:string;knowledge_item_id:string}
interface TestSession {scope?:string;topics?:string[];grade_version?:string;id:string;mode:TestMode;status:"active"|"completed"|"abandoned";kind?:KnowledgeKind;errors_only?:boolean;subject:string;grade:number;topic:string|null;version:number;answered:number;total:number|null;question:Question|null;feedback:Feedback|null;score:number|null;correct?:number;result:Feedback[]|null}
interface Statistics {materials:number;learned:number;modes:Record<TestMode,{total:number;correct:number}>;weak_topics:{topic:string;total:number;errors:number}[];exams:{id:string;score:number;finished_at:string}[];mistakes:(Feedback&{answered_at:string})[]}
type Mode = "login" | "register" | "verify" | "forgot" | "reset" | "resend" | "vk-enroll";
type Page = "home"|"study"|"training"|"exam"|"progress"|"profile"|"admin"|"rbac"|"decks"|"community";
const pages:Page[]=["home","study","training","exam","progress","profile","admin","rbac","decks","community"];
const pageLabels:Record<Page,string>={home:"Главная",study:"Заучивание",training:"Тренировка",exam:"Контрольная",progress:"Прогресс",profile:"Профиль",admin:"Управление",rbac:"Роли и права доступа",decks:"Мои наборы",community:"Библиотека сообщества"};
const iconPaths:Record<string,string[]>={home:["M3 10l9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"],study:["M5 5h13a2 2 0 0 1 2 2v12H7a3 3 0 0 1-3-3V5z","M4 16a3 3 0 0 1 3-3h13","M8 8h8"],training:["M13 2L4 14h7l-1 8 10-12h-7z"],exam:["M6 4h12v17H6z","M9 4V2h6v2","M9 10h6","M9 14h6","M9 18h4"],progress:["M4 20h16","M6 16v-5","M12 16V4","M18 16V8"],profile:["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z","M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2"],admin:["M12 3l8 4v5c0 5-4 8-8 10-4-2-8-5-8-10V7z","M9 12l2 2 4-4"],arrow:["M5 12h14","M13 6l6 6-6 6"],star:["M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-2.9-5.6 2.9 1.1-6.2L3 9.6l6.2-.9z"]};
function glyph(name:string){return h("svg",{viewBox:"0 0 24 24",width:24,height:24,fill:"none",stroke:"currentColor","stroke-width":1.8,"stroke-linecap":"round","stroke-linejoin":"round","aria-hidden":"true"},(iconPaths[name]??iconPaths.arrow).map(d=>h("path",{d})));}
async function api<T>(path: string, method = "GET", body?: object): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    method, credentials: "same-origin", cache: "no-store",
    headers: body ? {"Content-Type": "application/json"} : {},
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) {
    const message: Record<number, string> = {400:"Некорректный или просроченный код.",401:"Проверьте email, пароль и подтверждение почты.",403:"Действие недоступно.",409:path==="/auth/register"?"Аккаунт уже существует.":"Конфликт состояния. Обновите данные и повторите действие.",422:"Проверьте введённые данные. ",429:"Слишком много попыток. Повторите позже."};
    if((path.startsWith("/assessment/")||/^\/users\/plans\/[^/]+\/exam$/.test(path))&&response.status===409){
      const detail=await response.json().catch(()=>null);
      if(detail?.detail?.code==="insufficient_questions")throw new Error("Недостаточно вопросов: доступно "+detail.detail.available+", нужно "+detail.detail.required+". Выберите более широкую тему.");
      if(detail?.detail==="Finish or abandon the active round first")throw new Error("Сначала завершите или отмените активную контрольную.");
      throw new Error("Состояние раунда изменилось. Возобновите его.");
    }
    throw new Error(message[response.status] ?? "Не удалось выполнить запрос.");
  }
  return response.json() as Promise<T>;
}

createApp({
  setup() {
    const page=ref<Page>("home");
    function readPage():Page{const p=location.hash.slice(1) as Page;return pages.includes(p)?p:"home";}
    function can(permission:string){return !!(profile.value?.is_admin||profile.value?.permissions?.includes(permission));}
    function canManage(){return ["content.import","reports.view","system.monitor","audit.view","community.moderate"].some(can);}
    function allowedPage(p:Page){return p==="rbac"?!!profile.value?.is_admin:p==="admin"?canManage():true;}
    function go(p:Page){
      if(!allowedPage(p))p="home";
      if(page.value!==p){page.value=p;location.hash=p;}
    }
    function hashChanged(){const p=readPage();page.value=allowedPage(p)?p:"home";}
    onMounted(()=>{page.value=readPage();window.addEventListener("hashchange",hashChanged);});
    onUnmounted(()=>window.removeEventListener("hashchange",hashChanged));
    watch(page,async()=>{await nextTick();window.scrollTo(0,0);document.getElementById("page-title")?.focus({preventScroll:true});});
    const testEmail = ref(true);
    const deletionToken=ref(""), deletionConfirmed=ref(false), deletionRequested=ref(false);
    const deletionLink=location.hash.match(/^#delete=([A-Za-z0-9_-]{43})$/);
    if(deletionLink){deletionToken.value=deletionLink[1];deletionRequested.value=true;window.history.replaceState(null,"",location.pathname+"#profile");}
    function deletionPanel(){
      return h("section",{class:"settings-card"},[
        h("h2","Удаление аккаунта"),
        h("p",{class:"hint"},"Аккаунт, личные наборы (включая опубликованные), прогресс и история будут удалены без возможности восстановления. Резервные копии удаляются по регламенту хранения."),
        button("Запросить подтверждение удаления",()=>void act(async generation=>{
          const result=await api<{test_deletion_token?:string}>("/profile/delete/request","POST",{});
          deletionRequested.value=true;deletionConfirmed.value=false;
          deletionToken.value=result.test_deletion_token??"";
          if(generation===noticeGeneration)message.value="Подтвердите удаление по ссылке из письма.";
        })),
        deletionRequested.value?h("div",[
          testEmail.value?field("Тестовый код удаления",deletionToken,{autocomplete:"off",maxlength:43}):h("p",{class:"hint"},"Откройте ссылку из письма в браузере, в котором выполнен вход."),
          h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:deletionConfirmed.value,onChange:(e:Event)=>deletionConfirmed.value=(e.target as HTMLInputElement).checked}),"Я понимаю, что удаление необратимо"]),
          h("button",{type:"button",disabled:busy.value||!deletionConfirmed.value||deletionToken.value.length!==43,onClick:()=>void act(async()=>{
            await api("/profile/delete/confirm","POST",{token:deletionToken.value});
            deletionToken.value="";deletionRequested.value=false;deletionConfirmed.value=false;
            profile.value=null;password.value="";email.value="";name.value="";theme.value="system";mode.value="login";
            message.value="Аккаунт удалён.";
            location.replace(location.pathname);
          })},"Удалить аккаунт навсегда")
        ]):null
      ]);
    }
    const enabled = ref(false), ready = ref(false), busy = ref(false);
    const health = ref<Health | null>(null), profile = ref<Profile | null>(null);
    const vkEnabled=ref(false), vkLinked=ref(false);
    async function startVk(link=false){await act(async()=>{const r=await api<{url:string}>("/auth/oauth/vk/start","POST",{link});window.location.assign(r.url);});}
    const mode = ref<Mode>("login"), email = ref(""), password = ref(""), name = ref(""), grade = ref(7);
    const timezone=ref("Europe/Moscow"), dailyLimit=ref(20), requireRating=ref(true),honorExclusions=ref(false);
    const theme = ref<Profile["theme"]>("system"), token = ref(""), message = ref(""), error = ref("");
    let noticeGeneration=0, successTimer:ReturnType<typeof setTimeout>|undefined;
    function clearGlobalNotice(){
      if(successTimer!==undefined){clearTimeout(successTimer);successTimer=undefined;}
      message.value="";error.value="";
    }
    function showPageSuccess(value:string,generation:number){
      if(generation!==noticeGeneration||!profile.value)return;
      clearGlobalNotice();message.value=value;
      successTimer=setTimeout(()=>{
        successTimer=undefined;
        if(generation===noticeGeneration&&message.value===value)message.value="";
      },3000);
    }
    watch(page,()=>{
      noticeGeneration++;
      // Keep login/verification instructions visible in the authentication shell.
      if(profile.value)clearGlobalNotice();
    },{flush:"sync"});
    onUnmounted(()=>{noticeGeneration++;clearGlobalNotice();});
    const subjects = ref<Subject[]>([]), selectedSubject = ref("history"), catalogGrade = ref(7);
    const catalog = ref<Catalog|null>(null), catalogError = ref(""), catalogLoading = ref(false);
    const basicScope:ProgramScope={code:"basic",name:"Базовая программа"};
    const programScope=ref("basic"), programScopes=ref<ProgramScope[]>([basicScope]);
    const gradeProgramFilter=()=>new URLSearchParams({subject:selectedSubject.value,grade:String(catalogGrade.value)}).toString();
    const programFilter=()=>gradeProgramFilter()+"&scope="+encodeURIComponent(programScope.value);
    const programLabel=(code:string)=>programScopes.value.find(x=>x.code===code)?.name??
      (code==="advanced"?"Углублённая программа":code.startsWith("region-")?"Региональный курс ("+code.slice(7).toUpperCase()+")":basicScope.name);
    watch([selectedSubject,catalogGrade],()=>{programScope.value="basic";programScopes.value=[basicScope];},{flush:"sync"});

    let catalogRequest = 0;
    async function loadCatalog() {
      const request = ++catalogRequest;
      catalogLoading.value = true; catalogError.value = ""; catalog.value = null;
      try {
        const list = await api<Subject[]>("/catalog/subjects");
        if (request !== catalogRequest) return;
        subjects.value = list;
        if (!list.some(s=>s.code===selectedSubject.value)) selectedSubject.value = list[0]?.code ?? "";
        if(!selectedSubject.value)return;
        const choices=await api<ProgramScope[]>("/catalog/scopes?"+gradeProgramFilter()+(page.value==="training"?"&include_open_practice=true":""));
        if (request !== catalogRequest) return;
        programScopes.value=choices;
        if(!choices.some(x=>x.code===programScope.value))programScope.value="basic";
        const result = await api<Catalog>("/catalog/topics?"+programFilter());
        if (request === catalogRequest) catalog.value = result;
      } catch { if (request === catalogRequest) catalogError.value = "Не удалось загрузить каталог."; }
      finally { if (request === catalogRequest) catalogLoading.value = false; }
    }
    watch(()=>profile.value?.email, (value)=>{ if(value){catalogGrade.value=profile.value?.current_grade??7;void loadCatalog();}else{++catalogRequest;subjects.value=[];catalog.value=null;programScope.value="basic";programScopes.value=[basicScope];} });
    watch([selectedSubject,catalogGrade,programScope],()=>{if(profile.value)void loadCatalog();});
    watch(()=>page.value==="training",()=>{if(profile.value)void loadCatalog();});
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
    async function loadHistory(){const g=generation;try{const rows=await api<ImportJob[]>("/admin/imports");if(g===generation&&can("content.import"))history.value=rows;}catch{if(g===generation)importError.value="Не удалось загрузить журнал.";}}
    watch(()=>can("content.import"),value=>{resetImport();importFile.value=null;history.value=[];publish.value=false;if(value)void loadHistory();});
    async function runImport(mode:"dry-run"|"upsert"){
      const file=importFile.value, prior=preview.value,g=generation;
      if(!can("content.import")||publish.value&&!can("content.publish")||!file||importing.value||(mode==="upsert"&&!prior))return;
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
      if(!can("system.monitor")){hostMetrics.value=null;return;}
      try{const data=await api<HostMetrics>("/admin/monitoring");if(request===monitorRequest&&can("system.monitor"))hostMetrics.value=data;}
      catch{if(request===monitorRequest)hostMetrics.value={status:"unavailable"};}
    }
    watch(()=>can("system.monitor"),()=>{hostMetrics.value=null;dbSize.value=null;void loadMonitoring();if(can("system.monitor"))void loadDbSize();});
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
    const kind=ref<KnowledgeKind>("all"), errorsOnly=ref(false), knowledgeMap=ref<KnowledgeMap|null>(null), mapError=ref("");
    const dbSize=ref<number|null>(null), studyTopic=ref(""), studyMode=ref<StudyMode>("today"), studyCards=ref<StudyCard[]>([]), studyIndex=ref(0), flipped=ref(false), studyBusy=ref(false), studyError=ref(""), studyStarted=ref(false), studyNotice=ref("");
    const dailyQueue=ref<DailyQueue|null>(null), queueError=ref(""), queueLoading=ref(false);
    let queueRequest=0, studyGeneration=0, reviewRequest="", pendingRating=0;
    function studyFilter(){return programFilter()+"&kind="+kind.value+(studyTopic.value?"&topic="+encodeURIComponent(studyTopic.value):"");}
    async function loadQueue(){
      const id=++queueRequest;
      queueError.value="";
      if(!profile.value||!selectedSubject.value){dailyQueue.value=null;queueLoading.value=false;return;}
      queueLoading.value=true;
      try{const q=await api<DailyQueue>("/learning/today?"+studyFilter());if(id===queueRequest&&profile.value)dailyQueue.value=q;}
      catch{if(id===queueRequest){dailyQueue.value=null;queueError.value="Не удалось загрузить дневную очередь.";}}
      finally{if(id===queueRequest)queueLoading.value=false;}
    }
    async function toggleFavorite(){
      const card=studyCards.value[studyIndex.value],g=studyGeneration;
      if(!card||studyBusy.value)return;
      studyBusy.value=true;studyError.value="";
      try{
        const r=await api<{favorite:boolean}>("/learning/favorites/"+encodeURIComponent(card.knowledge_item_id),"PUT",{favorite:!card.favorite,subject:selectedSubject.value,grade:catalogGrade.value,scope:programScope.value});
        if(g!==studyGeneration)return;
        card.favorite=r.favorite;
        if(studyMode.value==="favorites"&&!r.favorite){studyCards.value.splice(studyIndex.value,1);flipped.value=false;reviewRequest="";pendingRating=0;}
        void loadQueue();
      }catch{if(g===studyGeneration)studyError.value="Не удалось изменить избранное.";}
      finally{if(g===studyGeneration)studyBusy.value=false;}
    }
    const studyOrder=ref("priority"),studyCollection=ref(""),studyOffset=ref(0),studyPageFull=ref(false),studySeen=ref<string[]>([]),studyPaused=ref(false),ratedCards=ref<string[]>([]);
    function clearStudy(){studySeen.value=[];studyOffset.value=0;studyPageFull.value=false;studyPaused.value=false;ratedCards.value=[];studyGeneration++;studyCards.value=[];studyIndex.value=0;flipped.value=false;studyStarted.value=false;studyBusy.value=false;studyError.value="";studyNotice.value="";reviewRequest="";pendingRating=0;}
    watch([selectedSubject,catalogGrade,programScope],()=>{studyTopic.value="";clearStudy();},{flush:"sync"});
    watch([studyTopic,studyMode,kind,studyOrder,studyCollection],clearStudy,{flush:"sync"});
    watch([selectedSubject,catalogGrade,programScope,studyTopic,kind,()=>profile.value?.email,()=>profile.value?.timezone,()=>profile.value?.daily_review_limit],()=>void loadQueue());
    watch(()=>profile.value?.email,()=>{clearStudy();dailyQueue.value=null;dbSize.value=null;if(can("system.monitor"))void loadDbSize();});
    async function loadDbSize(){if(!can("system.monitor")){dbSize.value=null;return;}try{dbSize.value=(await api<{database_size_bytes:number}>("/technical/database")).database_size_bytes;}catch{dbSize.value=null;}}
    async function startStudy(offset=0,continuing=false){
      const seen=continuing?[...studySeen.value,...studyCards.value.map(c=>c.knowledge_item_id)]:[];
      clearStudy();studySeen.value=Array.from(new Set(seen)).slice(-100);studyOffset.value=offset;const g=studyGeneration;studyBusy.value=true;
      try{
        const rows=await api<StudyCard[]>("/learning/cards?"+programFilter()+"&mode="+studyMode.value+"&kind="+kind.value+"&order="+studyOrder.value+"&offset="+offset+(studySeen.value.length?"&skip="+encodeURIComponent(studySeen.value.join(",")):"")+(studyCollection.value?"&collection="+studyCollection.value:"")+(studyTopic.value?"&topic="+encodeURIComponent(studyTopic.value):""));
        if(g!==studyGeneration)return;
        studyCards.value=rows;studyPageFull.value=rows.length===100;studyStarted.value=true;
        if(rows.length){await nextTick();if(g===studyGeneration&&page.value==="study")window.scrollTo({top:0,behavior:"auto"});}
      }catch(e){if(g===studyGeneration)studyError.value=e instanceof Error?e.message:"Ошибка загрузки";}
      finally{if(g===studyGeneration)studyBusy.value=false;}
    }
    function browseNext(){if(studyBusy.value||!flipped.value||profile.value?.require_card_rating!==false||reviewRequest)return;studyIndex.value++;flipped.value=false;studyNotice.value="";}
    function activeStudy(){return !studyPaused.value&&studyStarted.value&&studyIndex.value<studyCards.value.length;}
    function moveStudy(delta:number){if(studyBusy.value||reviewRequest)return;studyIndex.value=Math.max(0,Math.min(studyCards.value.length,studyIndex.value+delta));flipped.value=false;}
    watch(()=>profile.value?.require_card_rating,(v,old)=>{if(v!==old&&old!==undefined)clearStudy();});
    async function rateCard(rating:number){
      const card=studyCards.value[studyIndex.value],g=studyGeneration;
      if(!card||!flipped.value||studyBusy.value||profile.value?.require_card_rating===false||ratedCards.value.includes(card.card_id))return;
      studyBusy.value=true;studyError.value="";
      if(!reviewRequest){reviewRequest=crypto.randomUUID();pendingRating=rating;}
      if(pendingRating!==rating){studyBusy.value=false;studyError.value="Повторите прежнюю оценку.";return;}
      try{
        const r=await api<{next_review_at:string}>("/learning/review","POST",{request_id:reviewRequest,knowledge_item_id:card.knowledge_item_id,card_id:card.card_id,direction:card.direction,semantic_revision:card.semantic_revision,version:card.version,rating,subject:selectedSubject.value,grade:catalogGrade.value,scope:programScope.value,topic:studyTopic.value||null});
        if(g!==studyGeneration)return;
        studyNotice.value="Следующее повторение: "+new Date(r.next_review_at).toLocaleString("ru-RU");
        ratedCards.value.push(card.card_id);studyIndex.value++;flipped.value=false;reviewRequest="";pendingRating=0;void loadQueue();void loadMap();
      }catch(e){if(g===studyGeneration)studyError.value="Не удалось сохранить ответ. Повторите ту же оценку или начните заново.";}
      finally{if(g===studyGeneration)studyBusy.value=false;}
    }
    const testMode=ref<TestMode>("training"),testSession=ref<TestSession|null>(null),testBusy=ref(false),testError=ref(""),stats=ref<Statistics|null>(null),statsError=ref("");
    let testGeneration=0,statsGeneration=0,mapGeneration=0;
    async function loadMap(){const g=++mapGeneration;knowledgeMap.value=null;mapError.value="";if(!profile.value||!selectedSubject.value)return;try{const result=await api<KnowledgeMap>("/assessment/knowledge-map?"+programFilter()+"&kind="+kind.value);if(g===mapGeneration&&profile.value)knowledgeMap.value=result;}catch{if(g===mapGeneration)mapError.value="Не удалось загрузить карту знаний.";}}
    watch([selectedSubject,catalogGrade,programScope,kind,()=>profile.value?.email],()=>void loadMap());
    function resetTest(){testGeneration++;testSession.value=null;testBusy.value=false;testError.value="";}
    async function loadStats(){
      const g=++statsGeneration;stats.value=null;statsError.value="";
      if(!profile.value||!selectedSubject.value)return;
      try{const r=await api<Statistics>("/assessment/statistics?"+programFilter()+(studyTopic.value?"&topic="+encodeURIComponent(studyTopic.value):""));if(g===statsGeneration&&profile.value)stats.value=r;}
      catch{if(g===statsGeneration)statsError.value="Не удалось загрузить статистику.";}
    }
    function activeTest(){return testSession.value?.status==="active"&&testSession.value.mode===page.value;}
    async function testAction(action:()=>Promise<TestSession|null>){
      if(testBusy.value)return;
      const g=testGeneration;testBusy.value=true;testError.value="";
      try{const r=await action();if(g!==testGeneration)return;testSession.value=r;void loadStats();void loadQueue();void loadMap();if(r&&page.value===r.mode){await nextTick();if(g===testGeneration&&page.value===r.mode){window.scrollTo(0,0);document.getElementById("round-question")?.focus({preventScroll:true});}}}
      catch(e){if(g===testGeneration)testError.value=e instanceof Error?e.message:"Ошибка тестирования.";}
      finally{if(g===testGeneration)testBusy.value=false;}
    }
    function resumeTest(){void testAction(()=>api<TestSession|null>("/assessment/active?mode="+testMode.value));}
    function startTest(){void testAction(()=>api<TestSession>("/assessment/start","POST",{mode:testMode.value,subject:selectedSubject.value,grade:catalogGrade.value,scope:programScope.value,topic:studyTopic.value||null,kind:kind.value,errors_only:testMode.value==="training"&&errorsOnly.value}));}
    function answerTest(index:number){const s=testSession.value;if(s?.question&&!s.feedback)void testAction(()=>api<TestSession>("/assessment/sessions/"+s.id+"/answer","POST",{question_id:s.question!.id,selected_index:index,version:s.version}));}
    function nextTest(){const s=testSession.value;if(s)void testAction(()=>api<TestSession>("/assessment/sessions/"+s.id+"/next","POST",{version:s.version}));}
    function abandonTest(){const s=testSession.value;if(s&&window.confirm("Завершить текущий раунд? Незаконченная контрольная не оценивается."))void testAction(()=>api<TestSession>("/assessment/sessions/"+s.id+"/abandon","POST",{}));}
    const reportDrafts=ref<Record<string,ReportDraft>>({});
    let reportGeneration=0;
    watch(()=>profile.value?.email,()=>{reportGeneration++;reportDrafts.value={};});
    function draftFor(id:string){return reportDrafts.value[id];}
    async function openReport(q:Feedback){
      if(!draftFor(q.id))reportDrafts.value[q.id]={open:true,reason:"wrong_answer",comment:"",busy:false,sent:false,error:""};
      const d=draftFor(q.id);d.open=true;
      const gen=reportGeneration;
      d.busy=true;
      try{const r=await api<{reported:boolean}>("/assessment/questions/"+q.id+"/report");if(gen===reportGeneration)d.sent=r.reported;}
      catch{if(gen===reportGeneration)d.error="Не удалось проверить статус. Можно повторить отправку.";}
      finally{if(gen===reportGeneration)d.busy=false;}
    }
    async function sendReport(q:Feedback){
      const d=draftFor(q.id),gen=reportGeneration;if(!d||d.busy||d.sent)return;d.busy=true;d.error="";
      try{await api("/assessment/questions/"+q.id+"/report","POST",{reason:d.reason,comment:d.comment});if(gen===reportGeneration)d.sent=true;}
      catch{if(gen===reportGeneration)d.error="Не удалось отправить сообщение. Повторите попытку.";}
      finally{if(gen===reportGeneration)d.busy=false;}
    }
    function reportView(q:Feedback){
      const d=draftFor(q.id);
      return h("div",{class:"question-report"},[
        d?.sent?h("p",{role:"status",class:"ok"},"Сообщение отправлено. Спасибо!"):!d?.open?h("button",{type:"button",class:"report-link",onClick:()=>void openReport(q)},"⚑ Сообщить об ошибке"):h("div",{class:"report-form"},[
          h("label",["Что не так?",h("select",{value:d.reason,disabled:d.busy,onChange:(e:Event)=>d.reason=(e.target as HTMLSelectElement).value},[h("option",{value:"wrong_answer"},"Неверный правильный ответ"),h("option",{value:"ambiguous"},"Неоднозначный вопрос"),h("option",{value:"other"},"Другая ошибка")])]),
          h("label",["Комментарий (необязательно)",h("textarea",{value:d.comment,maxlength:1000,rows:3,disabled:d.busy,placeholder:"Что следует исправить?",onInput:(e:Event)=>d.comment=(e.target as HTMLTextAreaElement).value})]),
          d.error?h("p",{role:"alert",class:"error"},d.error):null,
          h("button",{type:"button",disabled:d.busy,onClick:()=>void sendReport(q)},d.busy?"Отправка…":"Отправить"),
          h("button",{type:"button",class:"secondary",disabled:d.busy,onClick:()=>d.open=false},"Отмена")
        ])
      ]);
    }
    function assessmentFigure(q:Question,sid?:string){
      const f=q.figure;
      const uuid="[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
      const id=new RegExp("^"+uuid+"$");
      const src=sid&&id.test(sid)&&id.test(q.id)?"/api/v1/assessment/sessions/"+sid+"/questions/"+q.id+"/figure":null;
      return f&&src&&f.src===src&&typeof f.alt==="string"
        ?h("img",{key:src,class:"assessment-figure",src,alt:f.alt,decoding:"async",referrerpolicy:"no-referrer"})
        :null;
    }
    function feedbackView(q:Feedback,sid?:string){return h("article",{class:"test-feedback"},[h("strong",{class:q.correct?"ok":"error"},q.correct?"Верно":"Неверно"),h("p",q.prompt),assessmentFigure(q,sid),h("p","Ваш ответ: "+q.options[q.selected_index]),h("p","Правильный ответ: "+q.options[q.correct_index]),h("p",q.explanation),reportView(q)]);}
    const practiceRows=ref<OpenPractice[]>([]), practiceBusy=ref(false), practiceError=ref(false);
    const practiceMore=ref(false);
    let practiceGeneration=0, practiceOffset=0;
    const practiceLimit=20;
    async function loadPractice(){
      if(practiceBusy.value||!profile.value||page.value!=="training"||!selectedSubject.value)return;
      const generation=practiceGeneration;
      practiceBusy.value=true;practiceError.value=false;
      try{
        const result=await api<OpenPractice[]>("/catalog/open-practice?"+programFilter()+"&limit="+practiceLimit+"&offset="+practiceOffset);
        if(generation!==practiceGeneration)return;
        const seen=new Set(practiceRows.value.map(task=>task.id));
        practiceRows.value=[...practiceRows.value,...result.filter(task=>!seen.has(task.id))];
        practiceOffset+=result.length;
        practiceMore.value=result.length===practiceLimit&&practiceOffset<=10000;
      }catch{if(generation===practiceGeneration)practiceError.value=true;}
      finally{if(generation===practiceGeneration)practiceBusy.value=false;}
    }
    watch([page,selectedSubject,catalogGrade,programScope,()=>profile.value?.email],()=>{
      ++practiceGeneration;
      practiceRows.value=[];practiceBusy.value=false;practiceError.value=false;practiceMore.value=false;practiceOffset=0;
      void loadPractice();
    });
    onUnmounted(()=>{++practiceGeneration;});
    function practicePrompt(prompt:string){
      // Some source exercises use a text graph. Keep it literal and aligned
      // rather than wrapping it as prose; do not interpret it as HTML.
      const blocks=[...prompt.matchAll(/^```(?:text)?[\t ]*\r?\n([\s\S]*?)^```[\t ]*(?=\r?\n|$)/gm)];
      if(!blocks.length)return h("p",{class:"open-practice-prompt"},prompt);
      const parts=[];
      let offset=0;
      for(const block of blocks){
        const body=prompt.slice(offset,block.index).replace(/^\r?\n|\r?\n$/g,"");
        if(body)parts.push(h("p",{class:"open-practice-prompt"},body));
        parts.push(h("pre",{class:"open-practice-diagram",tabindex:0,"aria-label":"Текстовая схема"},block[1].replace(/\r?\n$/,"")));
        offset=block.index+block[0].length;
      }
      const rest=prompt.slice(offset).replace(/^\r?\n/,"");
      if(rest)parts.push(h("p",{class:"open-practice-prompt"},rest));
      return h("div",{class:"open-practice-stimulus"},parts);
    }
    function openPracticePanel(){
      return h("section",{class:"assessment open-practice","aria-labelledby":"open-practice-title","aria-busy":practiceBusy.value},[
        h("h2",{id:"open-practice-title"},"Открытые задания"),
        h("p",{class:"hint"},"Все темы выбранного предмета, класса и программы. Без автоматической оценки. Ответы и результаты не сохраняются."),
        practiceBusy.value?h("p",{role:"status"},"Загрузка заданий…"):null,
        practiceError.value?h("p",{role:"alert",class:"error"},"Не удалось загрузить открытые задания."):null,
        !practiceRows.value.length&&!practiceBusy.value&&!practiceError.value?h("p","Пока нет утверждённых открытых заданий."):null,
        ...practiceRows.value.map(task=>h("article",{class:"test-feedback",key:task.id+":"+task.version},[
          h("h3",practiceKinds[task.kind]),
          practicePrompt(task.prompt),
          ...practiceAttachments(task.id,task.attachments).map(file=>h("p",{class:"hint",key:file.href},[
            h("a",{href:file.href,download:file.filename},file.label),
            file.hasAttribution?[" · ",h("a",{href:worksheetAttribution},"Источники карты и лицензия")]:null
          ])),
          h("p",{class:"hint"},task.verification==="teacher-observation"?"Проверяет учитель":"Можно свериться с критериями"),
          h("details",[h("summary","Критерии проверки"),h("ul",task.rubric.map((criterion,i)=>h("li",{key:i},criterion)))]),
          /^https:\/\/fgosreestr\.edsoo\.ru\/(?:educational-program|api\/files\/foop)\/(33|34)$/.test(task.source.url)
            ?h("p",{class:"hint"},[h("a",{href:task.source.url,target:"_blank",rel:"noopener noreferrer"},"ФОП, п. "+task.source.section)])
            :null
        ])),
        practiceError.value||practiceMore.value?h("button",{type:"button",class:"secondary",disabled:practiceBusy.value,onClick:()=>void loadPractice()},practiceError.value?"Повторить загрузку заданий":"Показать ещё задания"):null
      ]);
    }
    function testPanel(){
      const s=testSession.value;
      const practiceOnly=page.value==="training"&&programScopes.value.some(x=>x.code===programScope.value&&x.open_practice_only);
      return h("section",{class:["assessment",activeTest()?"assessment-active":""]},[
        !activeTest()?h("div",{class:"assessment-setup"},[
        h("h2",page.value==="exam"?"Проверь себя":"Потренируйся"),
        h("p",{class:"hint"},"Активный раунд сохраняет исходные фильтры. Чтобы изменить их, завершите раунд."),
        page.value==="training"?h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:errorsOnly.value,disabled:testBusy.value||s?.status==="active",onChange:(e:Event)=>errorsOnly.value=(e.target as HTMLInputElement).checked}),"Только работа над ошибками"]):null,
        practiceOnly?h("p",{class:"hint"},"Для этой программы пока доступны только открытые задания."):null,
        h("button",{type:"button",class:"primary",disabled:practiceOnly||testBusy.value||catalogLoading.value||s?.status==="active",onClick:startTest},testMode.value==="exam"?"Начать контрольную (10 вопросов)":"Начать тренировку"),
        h("button",{type:"button",class:"secondary",disabled:testBusy.value,onClick:resumeTest},"Возобновить раунд")]):null,
        testError.value?h("p",{class:"error",role:"alert"},testError.value):null,
        activeTest()&&s?h("article",{class:"test-question"},[
          h("div",{class:"assessment-round-meta"},[h("span",{class:"hint"},s.grade+" класс · "+programLabel(s.scope??"basic")+" · "+(kinds.find(k=>k[0]===(s.kind??"event"))?.[1]??"")),h("strong",s.mode==="exam"?(s.answered+1)+" / 10":s.errors_only?"Ошибки":"Тренировка")]),s.mode==="exam"?h("progress",{max:10,value:s.answered,"aria-label":"Выполнено вопросов"}):null,
          s.feedback?h("div",{id:"round-question",tabindex:-1},[h("strong",{class:s.feedback.correct?"ok":"error"},s.feedback.correct?"Верно":"Неверно"),h("p",s.feedback.prompt),assessmentFigure(s.feedback,s.id),h("p","Ваш ответ: "+s.feedback.options[s.feedback.selected_index]),h("p","Правильный ответ: "+s.feedback.options[s.feedback.correct_index]),reportView(s.feedback),h("button",{type:"button",class:"next-question",disabled:testBusy.value,onClick:nextTest},"Следующий вопрос →"),h("p",{class:"hint"},s.feedback.explanation)]):s.question?[h("h3",{id:"round-question",tabindex:-1},s.question.prompt),assessmentFigure(s.question,s.id),...s.question.options.map((option,i)=>h("button",{type:"button",class:"test-option",disabled:testBusy.value,onClick:()=>answerTest(i)},[h("span",{class:"option-letter"},["А","Б","В","Г"][i]),h("span",option)]))]:null,
          h("details",{class:"round-context"},[h("summary","Параметры раунда"),h("p",{class:"hint"},(subjects.value.find(x=>x.code===s.subject)?.name??s.subject)+" · "+(s.topic?(catalog.value?.topics.find(t=>t.code===s.topic)?.name??s.topic):"Все темы"))]),
          h("button",{type:"button",class:"secondary round-finish",disabled:testBusy.value,onClick:abandonTest},s.mode==="exam"?"Отменить контрольную":"Завершить тренировку")
        ]):s?.status==="completed"&&s.mode==="training"?h("p",{class:"ok",role:"status"},"Работа над ошибками завершена: все доступные ошибки исправлены."):s?.status==="completed"?h("article",{class:"test-question"},[h("h3","Оценка: "+s.score),h("p","Правильных ответов: "+s.correct+" из 10"),...(s.result??[]).map(q=>feedbackView(q,s.id))]):s?.status==="abandoned"?h("p","Раунд завершён без оценки."):null
      ]);
    }
    const historicalResult=ref<TestSession|null>(null), historyError=ref("");
    async function showResult(id:string){historicalResult.value=null;historyError.value="";try{historicalResult.value=await api<TestSession>("/assessment/sessions/"+id);}catch{historyError.value="Не удалось открыть результат.";}}
    watch(()=>profile.value?.email,()=>{historicalResult.value=null;historyError.value="";});
    function knowledgePanel(){const m=knowledgeMap.value;return h("section",{class:"assessment"},[h("h2","Карта знаний"),h("p",{class:"hint"},"Охват — карточки с актуальным прогрессом. Успешность — последние ответы по проверенным материалам, не оценка освоения."),mapError.value?h("p",{class:"error"},mapError.value):null,m?h("p","Ошибок для тренировки: "+m.errors):h("p","Загрузка…"),m?h("button",{type:"button",class:"secondary",onClick:()=>{errorsOnly.value=true;studyTopic.value="";go("training");}},"Работа над ошибками"):null,...(m?.topics??[]).filter(t=>t.materials>0).map(t=>h("article",{class:"test-feedback",key:t.id},[h("strong",t.name),h("p","Охват: "+t.reviewed+" / "+t.materials),h("progress",{max:t.materials,value:t.reviewed,"aria-label":"Охват "+t.name}),h("p","Верно по последним ответам: "+t.correct+" / "+t.tested+" · К повторению: "+t.due),h("button",{type:"button",class:"secondary",onClick:()=>{studyTopic.value=t.code;go("study");}},"Учить тему"),h("button",{type:"button",class:"secondary",onClick:()=>{studyTopic.value=t.code;errorsOnly.value=false;go("training");}},"Тренировать")]))]);}
    function statsPanel(){
      const s=stats.value;
      return h("section",{class:"assessment"},[h("h2","Моя статистика"),studyTopic.value?h("button",{type:"button",class:"secondary",onClick:resetTopicProgress},"Сбросить FSRS по теме"):null,h("button",{type:"button",onClick:()=>void loadStats()},"Обновить статистику"),
        statsError.value?h("p",{class:"error"},statsError.value):null,
        s?[h("p","Материалов с прогрессом: "+s.learned+" из "+s.materials),
          ...(["training","exam"] as TestMode[]).map(m=>h("p",(m==="training"?"Тренировка":"Контрольные")+": "+s.modes[m].correct+" / "+s.modes[m].total+" верно")),
          h("h3","Темы с ошибками"),s.weak_topics.length?h("ul",s.weak_topics.map(t=>h("li",t.topic+": "+t.errors+" ошибок из "+t.total+" ответов"))):h("p",{class:"hint"},"Ошибок пока нет."),
          h("h3","Последние контрольные"),...s.exams.map(e=>h("p",[new Date(e.finished_at).toLocaleString("ru-RU")+" · оценка "+e.score+" ",h("button",{type:"button",disabled:testBusy.value,onClick:()=>void showResult(e.id)},"Результат")])),
          historyError.value?h("p",{class:"error"},historyError.value):null,
          historicalResult.value?h("article",{class:"test-question"},[h("h3","Результат: "+historicalResult.value.score),h("button",{type:"button",class:"secondary",onClick:()=>historicalResult.value=null},"Закрыть результат"),...(historicalResult.value.result??[]).map(q=>feedbackView(q,historicalResult.value?.id))]):null,
          h("details",[h("summary","Последние ошибки"),...s.mistakes.map(q=>feedbackView(q))])
        ]:null]);
    }
    watch(testMode,()=>{resetTest();if(profile.value)resumeTest();});
    watch(page,p=>{if(p==="training"||p==="exam"){if(testMode.value!==p)testMode.value=p;else if(!testSession.value)resumeTest();}if(p==="progress"){void loadStats();void loadMap();}if(p==="admin"){void refreshRelease();if(can("system.monitor")){void loadMonitoring();void loadDbSize();}if(can("content.import"))void loadHistory();if(can("audit.view"))void loadAudit();}});
    watch(()=>profile.value?.email,(v,old)=>{if(!v){page.value="home";location.hash="home";}else if(!old){if(!allowedPage(page.value))go("home");if(page.value==="exam")testMode.value="exam";}});
    watch(()=>profile.value?.email,()=>{resetTest();if(profile.value)resumeTest();});
    watch([selectedSubject,catalogGrade,programScope,studyTopic,()=>profile.value?.email],()=>void loadStats());
    watch(theme, value => document.documentElement.dataset.theme = value, {immediate: true});
    function setProfile(value: Profile) {
      profile.value = value;
      name.value = value.display_name; grade.value = value.current_grade; theme.value = value.theme;timezone.value=value.timezone;dailyLimit.value=value.daily_review_limit;requireRating.value=value.require_card_rating!==false;honorExclusions.value=value.honor_exclusions===true;
    }
    async function refresh() {
      try {
        health.value = await api<Health>("/health");
        const config = await api<{enabled:boolean,test_email?:boolean}>("/auth/config");
        enabled.value = config.enabled; testEmail.value = config.test_email !== false;
        if (enabled.value && !testEmail.value) {
          const match = window.location.hash.match(/^#(verify|reset)=([A-Za-z0-9_-]{43})$/);
          if (match) { token.value=match[2]; mode.value=match[1]==="verify"?"verify":"reset"; window.history.replaceState(null,"",window.location.pathname+window.location.search); }
        }
        if (enabled.value) {
          try {const vk=await api<{enabled:boolean,linked:boolean}>("/auth/oauth/vk/config");vkEnabled.value=vk.enabled;vkLinked.value=vk.linked;}catch{vkEnabled.value=false;}
          const result=window.location.hash.match(/^#vk=([a-z]+)$/);
          if(result){const messages:Record<string,string>={success:"Вход через VK ID выполнен.",linked:"VK ID привязан.",verify:"Подтвердите email по письму Zubrika, затем войдите через VK ID. Если письма нет, проверьте папку «Спам».",conflict:"Этот email или VK ID уже используется. Войдите обычным способом и привяжите VK в профиле.",email:"VK не предоставил email. Укажите его для завершения регистрации.",invalid:"Срок авторизации истёк. Повторите вход.",cancelled:"Вход отменён.",provider:"VK ID временно недоступен."};window.history.replaceState(null,"",window.location.pathname);message.value=messages[result[1]]??"Повторите вход.";}
          if(mode.value!=="verify"&&mode.value!=="reset"){try { setProfile(await api<Profile>("/profile")); } catch { profile.value = null; }}
          if(vkEnabled.value&&!profile.value&&mode.value==="login"){try{const enrollment=await api<{pending:boolean}>("/auth/oauth/vk/enrollment");if(enrollment.pending){mode.value="vk-enroll";}}catch{/* Restart VK login if enrollment expired. */}}
        }
      } catch { error.value = "Не удалось подключиться к сервису."; }
      finally { ready.value = true; }
    }
    onMounted(refresh);
    async function act(action: (generation:number) => Promise<void>) {
      if(busy.value)return;
      const generation=noticeGeneration, authenticated=!!profile.value;
      busy.value = true; clearGlobalNotice();
      try { await action(generation); } catch (e) {
        if(!authenticated||generation===noticeGeneration)error.value = e instanceof Error ? e.message : "Ошибка запроса.";
      }
      finally { busy.value = false; }
    }
    function switchMode(value: Mode) { mode.value = value; clearGlobalNotice(); }
    const submit = () => act(async () => {
      if (mode.value === "vk-enroll") {
        try{await api("/auth/oauth/vk/enrollment","POST",{email:email.value});}catch(e){throw new Error((e instanceof Error&&e.message.includes("Конфликт"))?"Этот email или VK ID уже используется. Войдите в существующий аккаунт и привяжите VK в профиле.":e instanceof Error?e.message:"Не удалось завершить регистрацию.");}
        mode.value="login";message.value="Подтвердите email по письму Zubrika, затем войдите через VK ID. Если письма нет, проверьте папку «Спам».";
      } else if (mode.value === "register") {
        const result = await api<{test_verification_token?:string}>("/auth/register", "POST", {email:email.value,password:password.value});
        token.value = result.test_verification_token ?? ""; password.value = ""; mode.value = testEmail.value ? "verify" : "login";
        message.value = testEmail.value ? "Тестовый код получен. Подтвердите email." : "Если регистрация возможна, письмо для подтверждения отправлено. Проверьте папку «Спам». Если письма нет, запросите его повторно через 2 минуты.";
      } else if (mode.value === "verify") {
        await api("/auth/verify", "POST", {token:token.value});
        token.value = ""; mode.value = "login"; message.value = "Email подтверждён. Войдите в аккаунт.";
      } else if (mode.value === "forgot" || mode.value === "resend") {
        await api("/auth/"+mode.value,"POST",{email:email.value}); mode.value="login";
        message.value="Если аккаунт существует и запрос допустим, письмо будет отправлено. Проверьте папку «Спам». Повторный запрос возможен через 2 минуты.";
      } else if (mode.value === "reset") {
        await api("/auth/reset","POST",{token:token.value,password:password.value}); token.value=""; password.value=""; profile.value=null; mode.value="login"; message.value="Пароль изменён. Войдите снова.";
      } else {
        await api("/auth/login", "POST", {email:email.value,password:password.value});
        password.value = ""; setProfile(await api<Profile>("/profile"));
      }
    });
    const field = (label: string, value: typeof email, attrs: Record<string,unknown> = {}) => h("label", [label,h("input",{...attrs,value:value.value,onInput:(e:Event)=>value.value=(e.target as HTMLInputElement).value})]);
    const gradeField = () => h("label",["Класс изучаемых материалов",h("select",{value:grade.value,onChange:(e:Event)=>grade.value=Number((e.target as HTMLSelectElement).value)},Array.from({length:7},(_,i)=>h("option",{value:i+5},String(i+5))))]);
    const button = (label:string, action:()=>void) => h("button",{type:"button",disabled:busy.value,onClick:action},label);
    function alertPanel(){return [error.value?h("p",{role:"alert",class:"error notice"},error.value):null,message.value?h("p",{role:"status",class:"ok notice"},message.value):null];}
    function profilePanel(){return h("form",{onSubmit:(e:Event)=>{e.preventDefault();void act(async generation=>{setProfile(await api<Profile>("/profile","PUT",{display_name:name.value,current_grade:grade.value,theme:theme.value,timezone:timezone.value,daily_review_limit:dailyLimit.value,require_card_rating:requireRating.value,honor_exclusions:honorExclusions.value}));showPageSuccess("Настройки сохранены.",generation);});}},[
        h("h2","Личный кабинет"),h("p",profile.value?.email),field("Псевдоним (необязательно)",name,{maxlength:60}),gradeField(),
        h("label",["Тема",h("select",{value:theme.value,onChange:(e:Event)=>theme.value=(e.target as HTMLSelectElement).value as Profile["theme"]},[h("option",{value:"system"},"Системная"),h("option",{value:"light"},"Светлая"),h("option",{value:"dark"},"Тёмная")])]),
        field("Часовой пояс (IANA)",timezone,{required:true,maxlength:64,placeholder:"Europe/Moscow"}),
        h("label",["Дневная цель (материалов)",h("input",{type:"number",min:5,max:100,required:true,value:dailyLimit.value,onInput:(e:Event)=>dailyLimit.value=Number((e.target as HTMLInputElement).value)})]),
        h("p",{class:"hint"},"Цель ограничивает новые материалы; необходимые повторения доступны всегда."),
        h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:honorExclusions.value,onChange:(e:Event)=>honorExclusions.value=(e.target as HTMLInputElement).checked}),"Учитывать исключённые материалы"]),
        h("p",{class:"hint"},"Исключённые материалы не участвуют в новых учебных раундах. История сохраняется."),
        h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:requireRating.value,onChange:(e:Event)=>requireRating.value=(e.target as HTMLInputElement).checked}),"Оценивать запоминание карточек (FSRS)"]),
        h("p",{class:"hint"},"Выключите для свободного просмотра без самооценок. Просмотр не изменяет интервалы повторения и дневную цель."),
        h("p",{class:"hint"},"Выбранный класс помогает подобрать материалы, но не ограничивает доступ."),
        h("button",{disabled:busy.value,type:"submit"},"Сохранить"),vkEnabled.value?(vkLinked.value?h("p","VK ID привязан"):button("Привязать VK ID",()=>void startVk(true))):null,button("Выйти",()=>{void act(async()=>{await api("/auth/logout","POST",{});profile.value=null;mode.value="login";theme.value="system";});})      ]);}
    function authLink(label:string,target:Mode){return h("a",{href:"#"+target,class:"auth-link",onClick:(e:MouseEvent)=>{e.preventDefault();if(!busy.value)switchMode(target);},"aria-disabled":busy.value},label);}
    function vkButton(){return h("button",{type:"button",class:"vk-id-button",disabled:busy.value,onClick:()=>void startVk()},[
      h("svg",{viewBox:"0 0 24 24",width:24,height:24,"aria-hidden":"true",fill:"currentColor"},[h("path",{d:"M12.9 19.7C5.1 19.7 1 14.4.8 5.5h3.9c.2 6.5 3.1 9.3 5.4 9.9V5.5h3.7v5.6c2.3-.3 4.7-2.8 5.5-5.6H23c-.6 3.4-3.2 5.9-5.1 7 1.9.9 4.9 3 6 7.2h-4c-.9-2.7-3-4.7-6.1-5v5h-.9Z"})]),"Войти через VK ID"
    ]);}
    function authPanel(){return h("form",{onSubmit:(e:Event)=>{e.preventDefault();void submit();}},[
        h("h2",({register:"Создать аккаунт",verify:"Подтвердить email",login:"Войти",forgot:"Восстановить пароль",reset:"Новый пароль",resend:"Повторить письмо","vk-enroll":"Завершить регистрацию через VK ID"})[mode.value]),
        mode.value==="vk-enroll"?[h("p",{class:"hint"},"Укажите email. Мы отправим ссылку для подтверждения."),field("Email",email,{type:"email",required:true,autocomplete:"email"})]:
        mode.value==="verify" ? (testEmail.value?field("Тестовый код",token,{required:true,autocomplete:"off"}):h("p","Подтвердите адрес электронной почты.")) : mode.value==="reset"?field("Новый пароль",password,{type:"password",required:true,minlength:8,maxlength:128,autocomplete:"new-password"}): [
          field("Email",email,{type:"email",required:true,autocomplete:"email"}),
          (mode.value==="forgot"||mode.value==="resend")?null:field("Пароль",password,{type:"password",required:true,minlength:8,maxlength:128,autocomplete:mode.value==="register"?"new-password":"current-password"}),
          null
        ],
        !testEmail.value&&mode.value==="resend"?h("p",{class:"hint"},"Проверьте папку «Спам». Повторное письмо можно запросить не чаще одного раза в 2 минуты. Используйте ссылку из последнего письма."):null,
        !testEmail.value&&mode.value==="login"?h("div",{class:"auth-forgot"},[authLink("Забыли пароль?","forgot")]):null,
        h("button",{type:"submit",class:"auth-submit",disabled:busy.value},({register:"Зарегистрироваться",verify:"Подтвердить",login:"Войти",forgot:"Отправить письмо",reset:"Сменить пароль",resend:"Отправить письмо","vk-enroll":"Подтвердить email"})[mode.value]),
        vkEnabled.value&&(mode.value==="login"||mode.value==="register")?h("div",{class:"auth-social"},[h("div",{class:"auth-separator"},[h("span","или")]),vkButton()]):null,
        h("div",{class:"auth-footer"},[mode.value==="login"?[h("span","Нет аккаунта? "),authLink("Создать аккаунт","register")]:authLink("Вернуться ко входу","login"),
          !testEmail.value&&mode.value==="login"?h("div",[authLink("Повторить письмо подтверждения","resend")]):null]),
        testEmail.value?h("p",{class:"hint"},"Закрытый тестовый режим. Используйте вымышленные email вида student@example.com и отдельный тестовый пароль."):null
      ]);}
    function filterPanel(){return h("section",{class:"filter-card"},[
      h("div",{class:"filter-grid"},[
        h("label",["Предмет",h("select",{value:selectedSubject.value,disabled:studyBusy.value||testBusy.value,onChange:(e:Event)=>selectedSubject.value=(e.target as HTMLSelectElement).value},subjects.value.map(s=>h("option",{value:s.code},s.name)))]),
        h("label",["Класс",h("select",{value:catalogGrade.value,disabled:studyBusy.value||testBusy.value,onChange:(e:Event)=>catalogGrade.value=Number((e.target as HTMLSelectElement).value)},Array.from({length:7},(_,i)=>h("option",{value:i+5},(i+5)+" класс")))]),
        programScopes.value.length>1?h("label",["Программа",h("select",{value:programScope.value,disabled:studyBusy.value||testBusy.value||catalogLoading.value,onChange:(e:Event)=>programScope.value=(e.target as HTMLSelectElement).value},programScopes.value.map(x=>h("option",{value:x.code,key:x.code},x.name)))]):null,
        h("label",["Тип материала",h("select",{value:kind.value,disabled:studyBusy.value||testBusy.value,onChange:(e:Event)=>kind.value=(e.target as HTMLSelectElement).value as KnowledgeKind},kinds.map(k=>h("option",{value:k[0]},k[1])))]),
        h("label",{class:"topic-filter"},["Тема",h("select",{value:studyTopic.value,disabled:studyBusy.value||testBusy.value||catalogLoading.value,onChange:(e:Event)=>studyTopic.value=(e.target as HTMLSelectElement).value},[h("option",{value:""},"Все темы"),...(catalog.value?.topics??[]).map(t=>h("option",{value:t.code},t.name))])])
      ]),
      catalogLoading.value?h("p",{class:"hint"},"Загрузка тем…"):catalogError.value?h("p",{class:"error"},catalogError.value):!catalog.value?.topics.length?h("p",{class:"hint"},"Для этого класса пока нет опубликованных тем."):null
    ]);}
    const excludedRows=ref<ExcludedMaterial[]>([]),excludedTotal=ref(0),excludedOffset=ref(0),excludedSearch=ref(""),excludedBusy=ref(false),excludedError=ref("");
    let exclusionGeneration=0;
    watch(()=>profile.value?.email,()=>{exclusionGeneration++;excludedRows.value=[];excludedTotal.value=0;excludedOffset.value=0;excludedSearch.value="";excludedBusy.value=false;excludedError.value="";});
    watch(()=>profile.value?.honor_exclusions,(v,old)=>{if(old!==undefined&&v!==old){clearStudy();void loadQueue();void loadMap();}});
    async function loadExcluded(){if(excludedBusy.value||!profile.value)return;const gen=exclusionGeneration;excludedBusy.value=true;excludedError.value="";
      try{const r=await api<{total:number;items:ExcludedMaterial[]}>("/users/exclusions?offset="+excludedOffset.value+"&search="+encodeURIComponent(excludedSearch.value));if(gen===exclusionGeneration){excludedRows.value=r.items;excludedTotal.value=r.total;}}
      catch{if(gen===exclusionGeneration)excludedError.value="Не удалось загрузить список.";}
      finally{if(gen===exclusionGeneration)excludedBusy.value=false;}}
    async function markExcluded(id:string,value:boolean,fromStudy=false){
      if(excludedBusy.value||!profile.value||fromStudy&&(studyBusy.value||reviewRequest))return;
      const gen=exclusionGeneration,studyGen=studyGeneration;excludedBusy.value=true;excludedError.value="";
      try{await api("/users/exclusions/"+id,"PUT",{excluded:value});if(gen!==exclusionGeneration)return;
        if(fromStudy&&studyGen===studyGeneration){const card=studyCards.value.find(c=>c.knowledge_item_id===id);if(card)card.excluded=value;if(value&&profile.value?.honor_exclusions){studyCards.value=studyCards.value.filter(c=>c.knowledge_item_id!==id);flipped.value=false;copyMaterial.value=null;}}
        excludedRows.value=excludedRows.value.filter(r=>r.id!==id);void loadQueue();void loadMap();
      }catch{if(gen===exclusionGeneration){excludedError.value="Не удалось изменить отметку.";if(fromStudy)studyError.value=excludedError.value;}}
      finally{if(gen===exclusionGeneration)excludedBusy.value=false;}
      if(!fromStudy&&gen===exclusionGeneration){excludedOffset.value=0;void loadExcluded();}
    }
    function exclusionsPanel(){return h("section",{class:"settings-card"},[h("h2","Исключённые материалы"),h("p",{class:"hint"},"Отметки сохраняются независимо от переключателя в профиле."),h("input",{placeholder:"Поиск по названию",maxlength:100,value:excludedSearch.value,onInput:(e:Event)=>excludedSearch.value=(e.target as HTMLInputElement).value}),h("button",{type:"button",disabled:excludedBusy.value,onClick:()=>{excludedOffset.value=0;void loadExcluded();}},"Найти / обновить"),excludedError.value?h("p",{class:"error",role:"alert"},excludedError.value):null,h("p","Найдено: "+excludedTotal.value),...excludedRows.value.map(r=>h("article",{class:"test-feedback",key:r.id},[h("strong",r.title),h("p",r.description),h("button",{type:"button",class:"secondary",disabled:excludedBusy.value,onClick:()=>void markExcluded(r.id,false)},"Вернуть в обучение")])),h("div",{class:"report-pagination"},[h("button",{type:"button",disabled:excludedBusy.value||excludedOffset.value===0,onClick:()=>{excludedOffset.value=Math.max(0,excludedOffset.value-50);void loadExcluded();}},"Назад"),h("button",{type:"button",disabled:excludedBusy.value||excludedOffset.value+50>=excludedTotal.value,onClick:()=>{excludedOffset.value+=50;void loadExcluded();}},"Далее")])]);}
    watch(page,p=>{if(p==="profile"&&profile.value)void loadExcluded();});
    function studyPanel(){return h("section",{class:["study",activeStudy()?"study-active":""]},[
        !activeStudy()?h("h2","Карточки памяти"):null,
        !activeStudy()?h("div",{class:"study-setup"},[

        h("label",["Режим",h("select",{value:studyMode.value,disabled:studyBusy.value,onChange:(e:Event)=>studyMode.value=(e.target as HTMLSelectElement).value as StudyMode},[h("option",{value:"today"},"Повторить сегодня"),h("option",{value:"due"},"Все доступные сейчас"),h("option",{value:"all"},"Все материалы"),h("option",{value:"favorites"},"Избранное"),h("option",{value:"difficult"},"Сложные материалы")])]),
        h("label",["Порядок",h("select",{value:studyOrder.value,onChange:(ev:Event)=>studyOrder.value=(ev.target as HTMLSelectElement).value},[h("option",{value:"priority"},"По приоритету"),h("option",{value:"sequential"},"По алфавиту"),h("option",{value:"random"},"Случайный")])]),
        h("label",["Подборка",h("select",{value:studyCollection.value,onChange:(ev:Event)=>studyCollection.value=(ev.target as HTMLSelectElement).value},[h("option",{value:""},"Все материалы"),...collections.value.map(x=>h("option",{value:x.id},x.name))])]),
        collectionControls(),
        dailyQueue.value?h("article",{key:"daily-queue",class:"daily-queue"},[
          h("h3","Сегодня · "+dailyQueue.value.date),
          h("p","Просрочено: "+dailyQueue.value.overdue+" · Повторить сейчас: "+(dailyQueue.value.overdue+dailyQueue.value.due+dailyQueue.value.changed+dailyQueue.value.error)+" · Новых всего: "+dailyQueue.value.new+" · Позже сегодня: "+dailyQueue.value.later_today),
          h("p","Изучено сегодня: "+dailyQueue.value.reviewed_today+" / "+dailyQueue.value.daily_limit+" · Доступно сейчас по плану: "+dailyQueue.value.available_now),
          h("p","Избранное: "+dailyQueue.value.favorites)
        ]):queueError.value?h("p",{class:"error"},queueError.value):null,
        h("button",{key:"study-start",type:"button",disabled:studyBusy.value||catalogLoading.value||queueLoading.value,onClick:()=>{void startStudy();}},studyStarted.value?"Начать новый раунд":"Начать заучивание"),studyPaused.value&&studyIndex.value<studyCards.value.length?h("button",{type:"button",onClick:()=>studyPaused.value=false},"Продолжить"):null,studyStarted.value&&studyIndex.value>=studyCards.value.length&&studyPageFull.value?h("button",{type:"button",onClick:()=>void startStudy(studyMode.value==="today"||studyMode.value==="due"?0:studyOffset.value+100,studyMode.value==="today"||studyMode.value==="due")},"Следующая порция"):null]):null,
        studyError.value?h("p",{role:"alert",class:"error"},studyError.value):null,
        activeStudy()?h("article",{class:"study-card"},[
          h("div",{class:"study-round-toolbar"},[h("button",{type:"button",class:"secondary round-exit",disabled:studyBusy.value||!!reviewRequest,onClick:()=>studyPaused.value=true},"← К настройкам"),h("span",{class:"hint"},(studyIndex.value+1)+" / "+studyCards.value.length),h("button",{type:"button",class:"favorite-button",disabled:studyBusy.value||!!reviewRequest,"aria-label":studyCards.value[studyIndex.value].favorite?"Убрать из избранного":"Добавить в избранное","aria-pressed":studyCards.value[studyIndex.value].favorite,onClick:()=>void toggleFavorite()},studyCards.value[studyIndex.value].favorite?"★":"☆")]),h("progress",{max:studyCards.value.length,value:studyIndex.value,"aria-label":"Прогресс раунда"}),h("div",{class:"report-pagination"},[h("button",{type:"button",class:"secondary",disabled:studyBusy.value||!!reviewRequest||studyIndex.value===0,onClick:()=>moveStudy(-1)},"Назад"),h("button",{type:"button",class:"secondary",disabled:studyBusy.value||!!reviewRequest,onClick:()=>moveStudy(1)},"Пропустить / далее")]),
          h("button",{key:studyCards.value[studyIndex.value].card_id,type:"button",class:["flip-card",flipped.value?"is-flipped":""],disabled:studyBusy.value||!!reviewRequest,"aria-label":flipped.value?"Ответ: "+studyCards.value[studyIndex.value].back+". Перевернуть к вопросу":"Вопрос: "+studyCards.value[studyIndex.value].front+". Показать ответ","aria-pressed":flipped.value,onClick:()=>flipped.value=!flipped.value},[
            h("span",{class:"flip-inner"},[
              h("span",{class:"flip-face flip-front","aria-hidden":"true"},[h("span",{class:"flip-label"},"ВОПРОС"),h("span",{class:"flip-text"},studyCards.value[studyIndex.value].front),h("span",{class:"flip-hint"},[h("span",{class:"flip-symbol"},"↻"),"Нажми, чтобы перевернуть"])]),
              h("span",{class:"flip-face flip-back","aria-hidden":"true"},[h("span",{class:"flip-label"},"ОТВЕТ"),h("span",{class:"flip-text"},studyCards.value[studyIndex.value].back),h("span",{class:"flip-hint"},[h("span",{class:"flip-symbol"},"↻"),"Нажми, чтобы вернуться"])] )
            ])
          ]),
          !flipped.value?h("p",{class:"hint flip-instruction"},"Вспомни ответ и переверни карточку."):ratedCards.value.includes(studyCards.value[studyIndex.value].card_id)?h("button",{type:"button",onClick:()=>moveStudy(1)},"Уже оценена · далее"):profile.value?.require_card_rating===false?h("button",{type:"button",class:"browse-next",disabled:studyBusy.value,onClick:browseNext},studyIndex.value+1===studyCards.value.length?"Завершить просмотр":"Следующая карточка →"):h("div",{class:"study-ratings"},["Не помню","Трудно","Хорошо","Легко"].map((label,i)=>h("button",{type:"button",disabled:studyBusy.value||!!reviewRequest&&pendingRating!==i+1,onClick:()=>void rateCard(i+1)},label))),
          flipped.value&&studyCards.value[studyIndex.value].explanation!==studyCards.value[studyIndex.value].back?h("p",{class:"flip-explanation",role:"status"},studyCards.value[studyIndex.value].explanation):null,
          profile.value?.require_card_rating===false?h("p",{class:"hint browse-mode"},"Свободный просмотр · без изменения FSRS"):null,
          h("button",{type:"button",class:"secondary",disabled:studyBusy.value||excludedBusy.value||!!reviewRequest,onClick:()=>{const c=studyCards.value[studyIndex.value];if(c)void markExcluded(c.knowledge_item_id,!c.excluded,true);}},studyCards.value[studyIndex.value].excluded?"Вернуть в обучение":"Исключить из обучения"),
          deckButton("В подборку",()=>addToCollection(studyCards.value[studyIndex.value].knowledge_item_id)),studyCollection.value?deckButton("Убрать из подборки",()=>{const id=studyCards.value[studyIndex.value].knowledge_item_id;void deckAction(async g=>{await api("/users/collections/"+studyCollection.value+"/member","PUT",{knowledge_item_id:id,included:false});if(g===deckGeneration){studyCards.value=studyCards.value.filter(c=>c.knowledge_item_id!==id);flipped.value=false;await reloadStudyTools(g);}});}):null,deckButton("Копировать в личный набор",copyStudyCard),copyPanel()
        ]):studyStarted.value?h("p",studyCards.value.length?"Раунд завершён.":"Нет доступных карточек."):null,
        studyNotice.value?h("p",{role:"status",class:"hint"},studyNotice.value):null
      ]);}
    const reportRows=ref<ReportRow[]>([]),reportStatus=ref("open"),reportOffset=ref(0),reportsBusy=ref(false),reportsError=ref("");
    const resolutions=ref<Record<string,string>>({});
    let adminReportGen=0;
    async function loadReports(){
      const gen=++adminReportGen;reportRows.value=[];reportsError.value="";
      if(!can("reports.view")){reportsBusy.value=false;return;}
      reportsBusy.value=true;
      try{const r=await api<ReportRow[]>("/admin/question-reports?status="+reportStatus.value+"&limit=50&offset="+reportOffset.value);if(gen===adminReportGen&&can("reports.view"))reportRows.value=r;}
      catch{if(gen===adminReportGen)reportsError.value="Не удалось загрузить сообщения.";}
      finally{if(gen===adminReportGen)reportsBusy.value=false;}
    }
    watch(()=>profile.value?.email,()=>{adminReportGen++;reportRows.value=[];resolutions.value={};reportsError.value="";reportsBusy.value=false;reportOffset.value=0;reportStatus.value="open";if(can("reports.view")&&page.value==="admin")void loadReports();});
    watch(()=>can("reports.view"),v=>{if(!v){adminReportGen++;reportRows.value=[];resolutions.value={};reportsBusy.value=false;}else if(page.value==="admin")void loadReports();});
    watch(page,p=>{if(p==="admin"&&can("reports.view"))void loadReports();});
    async function resolveReport(r:ReportRow,status:"resolved"|"rejected"){
      const note=(resolutions.value[r.attempt_id]??"").trim();if(!can("reports.resolve")||!note||reportsBusy.value)return;
      const gen=adminReportGen;reportsBusy.value=true;reportsError.value="";
      try{await api("/admin/question-reports/"+r.attempt_id,"PUT",{status,resolution:note});if(gen===adminReportGen){delete resolutions.value[r.attempt_id];await loadReports();}}
      catch{if(gen===adminReportGen)reportsError.value="Не удалось закрыть сообщение. Обновите список.";}
      finally{if(gen===adminReportGen)reportsBusy.value=false;}
    }
    function reportsPanel(){return h("section",{class:"admin-import"},[
      h("h2","Сообщения об ошибках в вопросах"),h("p",{class:"hint"},"Исправляйте исходный материал через проверенный импорт. Закрытие сообщения само по себе не меняет материал и оценки."),
      h("label",["Статус",h("select",{value:reportStatus.value,disabled:reportsBusy.value,onChange:(e:Event)=>{reportStatus.value=(e.target as HTMLSelectElement).value;reportOffset.value=0;void loadReports();}},[h("option",{value:"open"},"Новые"),h("option",{value:"resolved"},"Исправленные"),h("option",{value:"rejected"},"Отклонённые")])]),
      h("button",{type:"button",disabled:reportsBusy.value,onClick:()=>void loadReports()},"Обновить"),
      reportsError.value?h("p",{class:"error",role:"alert"},reportsError.value):null,
      !reportsBusy.value&&!reportRows.value.length?h("p",{class:"hint"},"Сообщений нет."):null,
      ...reportRows.value.map(r=>h("article",{class:"test-feedback",key:r.attempt_id},[
        h("p",{class:"hint"},new Date(r.created_at).toLocaleString("ru-RU")+" · "+r.grade+" класс · "+r.subject+" · "+r.mode),
        h("h3",r.reason==="wrong_answer"?"Неверный ответ":r.reason==="ambiguous"?"Неоднозначный вопрос":"Другая ошибка"),
        h("strong",r.question.prompt),h("ol",r.question.options.map((o,i)=>h("li",o+(i===r.question.correct_index?" (ответ системы)":"")+(i===r.selected_index?" (ответ ученика)":"")))),
        h("p",r.question.explanation),r.comment?h("p","Комментарий: "+r.comment):null,
        h("p",{class:"hint"},"ID материала: "+r.external_id+" · версия вопроса "+r.semantic_revision+" · текущая версия "+r.current_revision),
        r.status==="open"&&can("reports.resolve")?h("div",{class:"report-form"},[
          h("label",["Решение администратора",h("textarea",{rows:2,maxlength:1000,value:resolutions.value[r.attempt_id]??"",onInput:(e:Event)=>resolutions.value[r.attempt_id]=(e.target as HTMLTextAreaElement).value})]),
          h("button",{type:"button",disabled:reportsBusy.value||!(resolutions.value[r.attempt_id]??"").trim(),onClick:()=>void resolveReport(r,"resolved")},"Отметить исправленным"),
          h("button",{type:"button",class:"secondary",disabled:reportsBusy.value||!(resolutions.value[r.attempt_id]??"").trim(),onClick:()=>void resolveReport(r,"rejected")},"Отклонить")
        ]):r.status!=="open"?h("p","Решение: "+(r.resolution??"")):null
      ])),
      h("div",{class:"report-pagination"},[h("button",{type:"button",class:"secondary",disabled:reportsBusy.value||reportOffset.value===0,onClick:()=>{reportOffset.value=Math.max(0,reportOffset.value-50);void loadReports();}},"Назад"),h("button",{type:"button",class:"secondary",disabled:reportsBusy.value||reportRows.value.length<50,onClick:()=>{reportOffset.value+=50;void loadReports();}},"Далее")])
    ]);}
    const rbac=ref<RoleConfig|null>(null),roleCode=ref(""),roleName=ref(""),rolePerms=ref<string[]>([]),editingRole=ref(false),accountEmail=ref(""),roleAccount=ref<RoleAccount|null>(null),assigned=ref<string[]>([]),rbacBusy=ref(false),rbacError=ref(""),rbacNotice=ref("");
    const auditRows=ref<AuditEntry[]>([]),auditOffset=ref(0),auditBusy=ref(false),auditError=ref("");
    let accessGeneration=0;
    watch(()=>profile.value?.email,()=>{accessGeneration++;rbac.value=null;roleAccount.value=null;assigned.value=[];accountEmail.value="";roleCode.value="";roleName.value="";rolePerms.value=[];editingRole.value=false;rbacBusy.value=false;rbacError.value="";rbacNotice.value="";auditRows.value=[];auditOffset.value=0;auditBusy.value=false;auditError.value="";});
    watch(()=>can("content.publish"),v=>{if(!v){publish.value=false;resetImport();}});
    async function accessAction(fn:()=>Promise<void>){
      if(rbacBusy.value||!profile.value?.is_admin)return;const gen=accessGeneration;rbacBusy.value=true;rbacError.value="";rbacNotice.value="";
      try{await fn();}catch(e){if(gen===accessGeneration)rbacError.value=e instanceof Error?e.message:"Ошибка RBAC.";}
      finally{if(gen===accessGeneration)rbacBusy.value=false;}
    }
    function loadRbac(){void accessAction(async()=>{const gen=accessGeneration;const r=await api<RoleConfig>("/admin/rbac");if(gen===accessGeneration)rbac.value=r;});}
    watch(page,p=>{if(p==="rbac"&&profile.value?.is_admin)loadRbac();});
    watch(()=>profile.value?.is_admin,v=>{if(v&&page.value==="rbac")loadRbac();if(!v){rbac.value=null;roleAccount.value=null;}});
    function editRole(r?:RoleDef){roleCode.value=r?.code??"";roleName.value=r?.name??"";rolePerms.value=[...(r?.permissions??[])];editingRole.value=!!r;}
    function togglePerm(p:string,checked:boolean){const set=new Set(rolePerms.value);if(checked)set.add(p);else set.delete(p);if(checked&&p==="content.publish")set.add("content.import");if(checked&&p==="reports.resolve")set.add("reports.view");if(!checked&&p==="content.import")set.delete("content.publish");if(!checked&&p==="reports.view")set.delete("reports.resolve");rolePerms.value=[...set];}
    function saveRole(){void accessAction(async()=>{const gen=accessGeneration;await api("/admin/rbac/roles/"+encodeURIComponent(roleCode.value),"PUT",{code:roleCode.value,name:roleName.value,permissions:rolePerms.value});const r=await api<RoleConfig>("/admin/rbac");if(gen===accessGeneration){rbac.value=r;editRole();rbacNotice.value="Роль сохранена.";}});}
    function findAccount(){roleAccount.value=null;void accessAction(async()=>{const gen=accessGeneration;const r=await api<RoleAccount>("/admin/rbac/account?email="+encodeURIComponent(accountEmail.value.trim()));if(gen===accessGeneration){roleAccount.value=r;assigned.value=[...r.roles];}});}
    function saveAssignment(){const a=roleAccount.value;if(!a||!window.confirm("Сохранить набор ролей пользователя?"))return;void accessAction(async()=>{const gen=accessGeneration;const r=await api<RoleAccount>("/admin/rbac/account","PUT",{email:a.email,roles:assigned.value});if(gen===accessGeneration){roleAccount.value=r;assigned.value=[...r.roles];rbacNotice.value="Роли назначены.";}});}
    async function loadAudit(){if(!can("audit.view")||auditBusy.value)return;const gen=accessGeneration;auditBusy.value=true;auditError.value="";try{const r=await api<AuditEntry[]>("/admin/rbac/audit?offset="+auditOffset.value);if(gen===accessGeneration&&can("audit.view"))auditRows.value=r;}catch{if(gen===accessGeneration)auditError.value="Не удалось получить журнал.";}finally{if(gen===accessGeneration)auditBusy.value=false;}}
    function auditPanel(){return h("section",{class:"admin-import"},[h("h2","Журнал действий"),h("button",{type:"button",disabled:auditBusy.value,onClick:()=>void loadAudit()},"Обновить"),auditError.value?h("p",{class:"error"},auditError.value):null,...auditRows.value.map(r=>h("article",{class:"test-feedback",key:r.id},[h("strong",r.action),h("p",{class:"hint"},new Date(r.created_at).toLocaleString("ru-RU")+" · "+(r.actor_id??"CLI")),h("p","Объект: "+r.target),h("details",[h("summary","Подробности"),h("pre",{class:"audit-json"},JSON.stringify(r.details,null,2))])])),h("div",{class:"report-pagination"},[h("button",{type:"button",disabled:auditBusy.value||auditOffset.value===0,onClick:()=>{auditOffset.value=Math.max(0,auditOffset.value-50);void loadAudit();}},"Назад"),h("button",{type:"button",disabled:auditBusy.value||auditRows.value.length<50,onClick:()=>{auditOffset.value+=50;void loadAudit();}},"Далее")])]);}
    function rbacPanel(){const config=rbac.value;return h("div",{class:"admin-grid"},[
      h("section",{class:"admin-import"},[h("h2","Роли и полномочия"),h("p",{class:"hint"},"Пользовательские роли объединяют разрешения. Системный администратор защищён от изменения через веб."),h("button",{type:"button",disabled:rbacBusy.value,onClick:loadRbac},"Обновить"),rbacError.value?h("p",{class:"error",role:"alert"},rbacError.value):null,rbacNotice.value?h("p",{class:"ok",role:"status"},rbacNotice.value):null,
        ...(config?.roles??[]).map(r=>h("article",{class:"test-feedback",key:r.code},[h("strong",r.name+" ("+r.code+")"),h("p",{class:"hint"},r.permissions.map(p=>config?.permissions[p]??p).join(" · ")||"Без дополнительных полномочий"),r.code!=="admin"?h("div",[h("button",{type:"button",class:"secondary",disabled:rbacBusy.value,onClick:()=>editRole(r)},"Настроить"),!r.system?h("button",{type:"button",class:"secondary",disabled:rbacBusy.value,onClick:()=>{if(window.confirm("Удалить неиспользуемую роль?"))void accessAction(async()=>{await api("/admin/rbac/roles/"+r.code,"DELETE");rbac.value=await api<RoleConfig>("/admin/rbac");});}},"Удалить"):null]):h("p",{class:"hint"},"Системная роль, неизменяема")])),
        config?h("form",{class:"report-form",onSubmit:(ev:Event)=>{ev.preventDefault();saveRole();}},[h("h3",editingRole.value?"Изменить роль":"Новая роль"),h("label",["Код",h("input",{required:true,pattern:"[a-z][a-z0-9_]{1,31}",maxlength:32,disabled:editingRole.value||rbacBusy.value,value:roleCode.value,onInput:(ev:Event)=>roleCode.value=(ev.target as HTMLInputElement).value})]),h("label",["Название",h("input",{required:true,maxlength:100,value:roleName.value,onInput:(ev:Event)=>roleName.value=(ev.target as HTMLInputElement).value})]),...Object.entries(config.permissions).map(([p,n])=>h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:rolePerms.value.includes(p),disabled:rbacBusy.value,onChange:(ev:Event)=>togglePerm(p,(ev.target as HTMLInputElement).checked)}),n])),h("button",{type:"submit",disabled:rbacBusy.value},"Сохранить роль"),h("button",{type:"button",class:"secondary",disabled:rbacBusy.value,onClick:()=>editRole()},"Новая роль")]):null]),
      h("section",{class:"admin-import"},[h("h2","Назначение ролей"),h("label",["Email пользователя",h("input",{type:"email",value:accountEmail.value,onInput:(ev:Event)=>{accountEmail.value=(ev.target as HTMLInputElement).value;roleAccount.value=null;}})]),h("button",{type:"button",disabled:rbacBusy.value||!accountEmail.value.trim(),onClick:findAccount},"Найти"),roleAccount.value?h("div",{class:"report-form"},[h("p",roleAccount.value.email+" · "+roleAccount.value.status),...(config?.roles??[]).map(r=>h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:assigned.value.includes(r.code),disabled:r.code==="admin"||rbacBusy.value,onChange:(ev:Event)=>{const checked=(ev.target as HTMLInputElement).checked;assigned.value=checked?[...new Set([...assigned.value,r.code])]:assigned.value.filter(p=>p!==r.code);}}),r.name])),h("button",{type:"button",disabled:rbacBusy.value||roleAccount.value.status!=="active",onClick:saveAssignment},"Сохранить назначение")]):null])
    ]);}
    interface DeckSummary{id:string;name:string;subject:string;grade:number;publication_status?:string;card_count?:number}
    interface PersonalCard{id:string;front:string;back:string;explanation:string;options:string[];revision:number;version:number;due:boolean}
    interface SharedSummary{id:string;name:string;subject:string;grade:number;count:number;likes:number;liked:boolean}
    interface Snapshot{name:string;subject:string;grade:number;cards:Pick<PersonalCard,"front"|"back"|"explanation"|"options">[]}
    interface ModerationRow{id:string;snapshot:Snapshot;status:string;revision:number;reports:string[]}
    const myDecks=ref<DeckSummary[]>([]),deckId=ref(""),deckCards=ref<PersonalCard[]>([]),deckName=ref(""),deckSubject=ref("История"),deckGrade=ref(7),editDeckId=ref(""),cardFront=ref(""),cardBack=ref(""),cardExplain=ref(""),cardOptions=ref(""),editCardId=ref(""),deckBusy=ref(false),deckError=ref(""),deckMessage=ref(""),communitySearch=ref(""),communitySort=ref("popular"),communityOffset=ref(0),communityRows=ref<SharedSummary[]>([]),previewDeck=ref<Snapshot|null>(null),moderationRows=ref<ModerationRow[]>([]),moderationOffset=ref(0),deckRound=ref<PersonalCard[]>([]),deckRoundIndex=ref(0),deckFlipped=ref(false);
    interface PrivateQuestion{id:string;prompt:string;options:string[]}
    interface PrivateFeedback extends PrivateQuestion{selected_index:number;correct_index:number;correct:boolean;explanation:string}
    interface PrivateRound{id:string;mode:"training"|"exam";status:string;version:number;answered:number;total:number;question:PrivateQuestion|null;feedback:PrivateFeedback|null;result:PrivateFeedback[]|null;score:number|null}
    const privateRound=ref<PrivateRound|null>(null),privateHistory=ref<PrivateRound[]>([]),privateFeedback=ref(false);
    const deckTab=ref<"overview"|"cards"|"settings">("overview"),deckForm=ref(false),cardForm=ref(false),deckSearch=ref(""),deckFilter=ref("all"),cardSearch=ref(""),deckLoaded=ref(false);
    let personalReviewId="";
    let deckGeneration=0;
    watch(()=>profile.value?.email,()=>{deckGeneration++;deckTab.value="overview";deckForm.value=false;cardForm.value=false;deckSearch.value="";deckFilter.value="all";cardSearch.value="";deckLoaded.value=false;privateRound.value=null;privateHistory.value=[];privateFeedback.value=false;personalReviewId="";myDecks.value=[];deckId.value="";deckCards.value=[];deckRound.value=[];deckRoundIndex.value=0;deckFlipped.value=false;deckBusy.value=false;deckError.value="";deckMessage.value="";communityRows.value=[];previewDeck.value=null;moderationRows.value=[];editDeckId.value="";editCardId.value="";deckName.value="";cardFront.value="";cardBack.value="";cardExplain.value="";cardOptions.value="";});
    async function deckAction(fn:(g:number)=>Promise<void>){if(deckBusy.value||!profile.value)return;const g=deckGeneration;deckBusy.value=true;deckError.value="";deckMessage.value="";try{await fn(g);}catch(e){if(g===deckGeneration)deckError.value=e instanceof Error?e.message:"Не удалось выполнить действие.";}finally{if(g===deckGeneration)deckBusy.value=false;}}
    async function reloadDecks(g:number){const r=await api<DeckSummary[]>("/personal/decks");if(g===deckGeneration)myDecks.value=r;}
    async function reloadCards(g:number,did=deckId.value){if(!did)return;const r=await api<PersonalCard[]>("/personal/decks/"+did+"/cards");if(g===deckGeneration&&did===deckId.value){deckCards.value=r;deckLoaded.value=true;const h=await api<PrivateRound[]>("/personal/decks/"+did+"/rounds");if(g===deckGeneration&&did===deckId.value)privateHistory.value=h;}}
    function loadDecks(){void deckAction(reloadDecks);}
    function selectDeck(did:string){if(deckBusy.value)return;deckTab.value="overview";deckForm.value=false;cardForm.value=false;cardSearch.value="";deckLoaded.value=false;personalReviewId="";privateRound.value=null;privateHistory.value=[];deckId.value=did;deckCards.value=[];deckRound.value=[];editCardId.value="";cardFront.value="";cardBack.value="";cardExplain.value="";cardOptions.value="";void deckAction(g=>reloadCards(g,did));}
    function saveDeck(){void deckAction(async g=>{const id=editDeckId.value;const r=await api<{id:string}>("/personal/decks"+(id?"/"+id:""),id?"PUT":"POST",{name:deckName.value,subject:deckSubject.value,grade:deckGrade.value});if(g!==deckGeneration)return;editDeckId.value="";deckName.value="";deckForm.value=false;deckTab.value="overview";deckLoaded.value=false;deckId.value=r.id;await reloadDecks(g);await reloadCards(g,r.id);});}
    function savePersonalCard(){const did=deckId.value;if(!did)return;void deckAction(async g=>{const id=editCardId.value;await api("/personal/decks/"+did+"/cards"+(id?"/"+id:""),id?"PUT":"POST",{front:cardFront.value,back:cardBack.value,explanation:cardExplain.value,options:cardOptions.value.split("\n").map(x=>x.trim()).filter(Boolean)});if(g!==deckGeneration)return;editCardId.value="";cardFront.value="";cardBack.value="";cardExplain.value="";cardOptions.value="";cardForm.value=false;await reloadDecks(g);await reloadCards(g,did);});}
    function deleteDeck(d:DeckSummary){if(!window.confirm("Удалить набор и его карточки?"))return;void deckAction(async g=>{await api("/personal/decks/"+d.id,"DELETE");if(g!==deckGeneration)return;if(deckId.value===d.id){deckId.value="";deckCards.value=[];deckRound.value=[];deckForm.value=false;cardForm.value=false;privateRound.value=null;deckLoaded.value=false;}await reloadDecks(g);});}
    function deletePersonalCard(c:PersonalCard){if(!window.confirm("Удалить карточку?"))return;const did=deckId.value;void deckAction(async g=>{await api("/personal/decks/"+did+"/cards/"+c.id,"DELETE");if(g===deckGeneration){if(editCardId.value===c.id)cardForm.value=false;await reloadDecks(g);await reloadCards(g,did);}});}
    function publishDeck(withdraw=false){const did=deckId.value;if(!did||!window.confirm(withdraw?"Отозвать публикацию?":"Отправить снимок набора на модерацию?"))return;void deckAction(async g=>{await api("/personal/decks/"+did+(withdraw?"/withdraw":"/publish"),"POST",{});if(g!==deckGeneration)return;deckMessage.value=withdraw?"Публикация отозвана.":"Отправлено на модерацию.";await reloadDecks(g);});}
    function startDeckRound(due=false){personalReviewId="";privateRound.value=null;deckRound.value=deckCards.value.filter(c=>!due||c.due);deckRoundIndex.value=0;deckFlipped.value=false;}
    function ratePersonal(rating:number){const c=deckRound.value[deckRoundIndex.value],did=deckId.value;if(!c)return;void deckAction(async g=>{if(profile.value?.require_card_rating!==false){if(!personalReviewId)personalReviewId=crypto.randomUUID();await api("/personal/decks/"+did+"/cards/"+c.id+"/review","POST",{request_id:personalReviewId,rating,revision:c.revision,version:c.version});}if(g!==deckGeneration)return;personalReviewId="";deckRoundIndex.value++;deckFlipped.value=false;if(deckRoundIndex.value>=deckRound.value.length){deckRound.value=[];deckMessage.value="Раунд завершён.";await reloadCards(g,did);}});}
    function deckInput(label:string,value:string,change:(s:string)=>void,max=120){return h("label",[label,h("input",{value,maxlength:max,disabled:deckBusy.value,onInput:(ev:Event)=>change((ev.target as HTMLInputElement).value)})]);}
    function deckText(label:string,value:string,change:(s:string)=>void,max=2000){return h("label",[label,h("textarea",{value,maxlength:max,disabled:deckBusy.value,onInput:(ev:Event)=>change((ev.target as HTMLTextAreaElement).value)})]);}
    function deckButton(label:string,action:()=>void,disabled=false){return h("button",{type:"button",disabled:deckBusy.value||disabled,onClick:action},label);}
    function deckFeedback(){return [deckError.value?h("p",{class:"error",role:"alert"},deckError.value):null,deckMessage.value?h("p",{class:"hint",role:"status"},deckMessage.value):null];}
    function startPrivateTest(mode:"training"|"exam"){const did=deckId.value;void deckAction(async g=>{const r=await api<PrivateRound>("/personal/decks/"+did+"/rounds","POST",{mode});if(g===deckGeneration){privateRound.value=r;privateFeedback.value=!!r.feedback;}});}
    function privateAnswer(i:number){const r=privateRound.value,did=deckId.value;if(!r?.question)return;void deckAction(async g=>{const v=await api<PrivateRound>("/personal/decks/"+did+"/rounds/"+r.id+"/answer","POST",{question_id:r.question!.id,selected_index:i,version:r.version});if(g===deckGeneration){privateRound.value=v;privateFeedback.value=v.mode==="training";}});}
    function privateResult(f:PrivateFeedback){return h("article",{class:"test-feedback"},[h("strong",f.prompt),h("p",f.correct?"Верно":"Неверно"),h("p","Правильный ответ: "+f.options[f.correct_index]),h("p",f.explanation)]);}
    function privateTestPanel(r:PrivateRound){return h("section",{class:"study-card"},[h("h2",r.mode==="exam"?"Личная контрольная":"Личная тренировка"),h("p",r.answered+" / "+r.total),...deckFeedback(),r.status==="completed"?h("div",[r.score!==null?h("h3","Оценка: "+r.score):h("h3","Раунд завершён"),...(r.result??[]).map(privateResult)]):privateFeedback.value&&r.feedback?h("div",[privateResult(r.feedback),deckButton("Следующий вопрос",()=>privateFeedback.value=false)]):r.question?h("div",[h("h3",r.question.prompt),...r.question.options.map((x,i)=>h("button",{type:"button",class:"test-option",disabled:deckBusy.value,onClick:()=>privateAnswer(i)},[h("span",{class:"option-letter"},["А","Б","В","Г"][i]),h("span",x)]))]):null,deckButton("К набору",()=>{privateRound.value=null;void deckAction(g=>reloadCards(g));}),r.status==="active"?deckButton("Прервать",()=>{if(window.confirm("Прервать раунд?"))void deckAction(async g=>{await api("/personal/decks/"+deckId.value+"/rounds/"+r.id+"/abandon","POST",{});if(g===deckGeneration){privateRound.value=null;await reloadCards(g);}});}):null]);}
    function copyStudyCard(){const c=studyCards.value[studyIndex.value];if(!c)return;const material={id:c.knowledge_item_id,subject:selectedSubject.value,grade:catalogGrade.value,scope:programScope.value};const current=studyGeneration;void deckAction(async g=>{const list=await api<DeckSummary[]>("/personal/decks");if(g!==deckGeneration||current!==studyGeneration)return;myDecks.value=list;copyMaterial.value=material;copyTarget.value=list[0]?.id??"";});}
    const copyMaterial=ref<{id:string;subject:string;grade:number;scope:string}|null>(null),copyTarget=ref("");
    watch([selectedSubject,catalogGrade,programScope,()=>profile.value?.email],()=>{copyMaterial.value=null;copyTarget.value="";});
    function copyPanel(){return copyMaterial.value?h("section",{class:"test-feedback"},[h("label",["Копировать в набор",h("select",{value:copyTarget.value,onChange:(e:Event)=>copyTarget.value=(e.target as HTMLSelectElement).value},myDecks.value.map(d=>h("option",{value:d.id},d.name)))]),deckButton("Копировать",()=>void deckAction(async g=>{const c=copyMaterial.value;if(!c)return;await api("/personal/decks/"+copyTarget.value+"/copy-official","POST",{knowledge_item_id:c.id,subject:c.subject,grade:c.grade,scope:c.scope});if(g===deckGeneration){copyMaterial.value=null;studyNotice.value="Личная копия создана.";}}),!copyTarget.value),!myDecks.value.length?deckButton("Создать набор",()=>{copyMaterial.value=null;go("decks");}):null,deckButton("Отмена",()=>copyMaterial.value=null),...deckFeedback()]):null;}
    function publicationLabel(status?:string){return ({pending:"На модерации",approved:"Опубликован",rejected:"Отклонён",withdrawn:"Снят с публикации"} as Record<string,string>)[status??""]??"Личный";}
    function deckBack(){if(deckBusy.value)return;deckId.value="";deckCards.value=[];deckRound.value=[];privateRound.value=null;privateHistory.value=[];deckForm.value=false;cardForm.value=false;deckLoaded.value=false;deckError.value="";deckMessage.value="";}
    function beginDeckForm(d?:DeckSummary){editDeckId.value=d?.id??"";deckName.value=d?.name??"";deckSubject.value=d?.subject??"История";deckGrade.value=d?.grade??profile.value?.current_grade??7;deckForm.value=true;}
    function beginCardForm(c?:PersonalCard){editCardId.value=c?.id??"";cardFront.value=c?.front??"";cardBack.value=c?.back??"";cardExplain.value=c?.explanation??"";cardOptions.value=c?.options.join("\n")??"";cardForm.value=true;}
    function deckSmallButton(label:string,action:()=>void,disabled=false){return h("button",{type:"button",class:"secondary deck-small",disabled:deckBusy.value||disabled,onClick:action},label);}
    function deckFormPanel(){return h("section",{class:"deck-surface deck-editor"},[h("h2",editDeckId.value?"Редактирование набора":"Новый набор"),deckInput("Название",deckName.value,v=>deckName.value=v),deckInput("Предмет",deckSubject.value,v=>deckSubject.value=v),h("label",["Класс",h("input",{type:"number",min:5,max:11,value:deckGrade.value,disabled:deckBusy.value,onInput:(ev:Event)=>deckGrade.value=Number((ev.target as HTMLInputElement).value)})]),h("div",{class:"deck-actions"},[deckButton("Сохранить",saveDeck,!deckName.value.trim()||!deckSubject.value.trim()),deckSmallButton("Отмена",()=>deckForm.value=false)])]);}
    function cardFormPanel(){return h("section",{class:"deck-surface deck-editor"},[h("h2",editCardId.value?"Редактирование карточки":"Новая карточка"),deckText("Вопрос",cardFront.value,v=>cardFront.value=v,1000),deckText("Ответ",cardBack.value,v=>cardBack.value=v),deckText("Пояснение (необязательно)",cardExplain.value,v=>cardExplain.value=v),h("details",{open:cardOptions.value.trim()?true:undefined},[h("summary","Настройки тестового вопроса"),h("p",{class:"hint"},"Чтобы карточка участвовала в тестах, добавьте три различных неправильных ответа."),deckText("Неправильные варианты — по одному на строку",cardOptions.value,v=>cardOptions.value=v,6000)]),h("div",{class:"deck-actions"},[deckButton("Сохранить",savePersonalCard,!cardFront.value.trim()||!cardBack.value.trim()),deckSmallButton("Отмена",()=>cardForm.value=false)])]);}
    function deckModeTile(name:string,desc:string,icon:string,action:()=>void,disabled=false){return h("button",{type:"button",class:"deck-mode-tile",disabled:deckBusy.value||disabled,onClick:action},[h("span",{class:"deck-mode-icon"},glyph(icon)),h("span",{class:"deck-mode-copy"},[h("strong",name),h("small",desc)]),h("span",{"aria-hidden":"true"},"›")]);}
    function decksPanel(){
      if(privateRound.value)return h("div",{class:"deck-focus"},[privateTestPanel(privateRound.value)]);
      const c=deckRound.value[deckRoundIndex.value],d=myDecks.value.find(x=>x.id===deckId.value);
      if(c)return h("section",{class:"study-card deck-focus"},[h("div",{class:"deck-toolbar"},[deckSmallButton("← К набору",()=>{if(personalReviewId)return;deckRound.value=[];void deckAction(g=>reloadCards(g));},!!personalReviewId),h("span",{class:"hint"},(deckRoundIndex.value+1)+" / "+deckRound.value.length)]),h("progress",{max:deckRound.value.length,value:deckRoundIndex.value,"aria-label":"Прогресс заучивания"}),h("button",{type:"button",class:"personal-flip",disabled:deckBusy.value||!!personalReviewId,onClick:()=>deckFlipped.value=!deckFlipped.value,"aria-pressed":deckFlipped.value},[h("span",{class:"deck-flip-label"},deckFlipped.value?"ОТВЕТ":"ВОПРОС"),h("span",deckFlipped.value?c.back:c.front),h("small","Нажми, чтобы перевернуть")]),deckFlipped.value&&c.explanation?h("p",c.explanation):null,deckFlipped.value?h("div",{class:"study-ratings"},profile.value?.require_card_rating===false?[deckButton("Далее",()=>ratePersonal(3))]:["Не помню","Трудно","Хорошо","Легко"].map((x,i)=>deckButton(x,()=>ratePersonal(i+1)))):null,...deckFeedback()]);
      if(!d){
        const query=deckSearch.value.trim().toLocaleLowerCase(),rows=myDecks.value.filter(x=>(!query||(x.name+" "+x.subject).toLocaleLowerCase().includes(query))&&(deckFilter.value==="all"||(deckFilter.value==="published"?x.publication_status==="approved":x.publication_status!=="approved")));
        return h("div",{class:"deck-library"},[h("div",{class:"deck-toolbar"},[h("span",{class:"hint"},myDecks.value.length+" наборов"),h("div",{class:"deck-actions"},[deckSmallButton("Обновить",loadDecks),deckButton("+ Создать",()=>beginDeckForm())])]),...deckFeedback(),deckForm.value?deckFormPanel():null,h("input",{type:"search",placeholder:"Поиск по названию или предмету","aria-label":"Поиск наборов",value:deckSearch.value,onInput:(ev:Event)=>deckSearch.value=(ev.target as HTMLInputElement).value}),h("div",{class:"deck-tabs","aria-label":"Фильтр наборов"},[["all","Все"],["private","Личные"],["published","Опубликованные"]].map(([id,label])=>h("button",{type:"button",class:deckFilter.value===id?"active":"","aria-pressed":deckFilter.value===id,onClick:()=>deckFilter.value=id},label))),h("div",{class:"deck-grid"},rows.map(x=>h("article",{class:"deck-surface deck-tile",key:x.id},[h("div",{class:"deck-tile-head"},[h("span",{class:"deck-mode-icon"},glyph("layers")),h("div",{class:"deck-title"},[h("h3",x.name),h("p",{class:"hint"},x.subject+" · "+x.grade+" класс")])]),h("div",{class:"deck-meta"},[h("span",{class:"hint"},x.card_count===undefined?"":x.card_count+" карточек"),h("span",{class:"deck-status"},publicationLabel(x.publication_status))]),deckButton("Открыть набор",()=>selectDeck(x.id))]))),!rows.length?h("section",{class:"deck-surface deck-empty"},[h("h3",myDecks.value.length?"Ничего не найдено":"Здесь будут ваши наборы"),h("p",{class:"hint"},myDecks.value.length?"Измените условия поиска.":"Создайте первый набор или скопируйте готовый из сообщества."),!myDecks.value.length?deckSmallButton("Библиотека сообщества",()=>go("community")):null]):null]);
      }
      const due=deckCards.value.filter(x=>x.due).length,learned=deckCards.value.filter(x=>x.version>0).length,eligible=deckCards.value.filter(x=>x.options.length===3).length;
      const q=cardSearch.value.trim().toLocaleLowerCase(),filtered=deckCards.value.filter(x=>!q||(x.front+" "+x.back).toLocaleLowerCase().includes(q));
      const overview=h("div",{class:"deck-overview"},[h("div",{class:"deck-metrics"},[["Всего",deckCards.value.length],["Изучено",learned],["К повторению",due]].map(([label,n])=>h("div",{class:"deck-surface deck-metric"},[h("strong",String(n)),h("span",{class:"hint"},String(label))]))),h("section",{class:"deck-surface deck-progress"},[h("p",{class:"hint"},"Охват интервальным повторением"),h("progress",{max:Math.max(1,deckCards.value.length),value:learned,"aria-label":"Охват карточек"}),h("p",{class:"hint"},learned+" из "+deckCards.value.length+" карточек")]),h("div",{class:"deck-modes"},[deckModeTile("Заучивание","Все карточки","layers",()=>startDeckRound(),!deckCards.value.length),deckModeTile("Повторить по FSRS",due+" карточек доступны сейчас","study",()=>startDeckRound(true),!due),deckModeTile("Тренировка",eligible+" карточек с вариантами ответа","training",()=>startPrivateTest("training"),!eligible),deckModeTile("Контрольная","10 вопросов · итоговая оценка","exam",()=>startPrivateTest("exam"),eligible<10)]),h("details",{class:"deck-surface deck-history"},[h("summary","История учебных раундов"),...privateHistory.value.map(r=>deckSmallButton((r.mode==="exam"?"Контрольная":"Тренировка")+" · "+({active:"в процессе",completed:"завершено",abandoned:"прервано"} as Record<string,string>)[r.status]+" · "+r.answered+"/"+r.total,()=>{privateRound.value=r;privateFeedback.value=!!r.feedback;}))])]);
      const cardsView=h("div",{class:"deck-card-list"},[h("div",{class:"deck-toolbar"},[h("span",{class:"hint"},deckCards.value.length+" карточек"),deckButton("+ Добавить",()=>beginCardForm())]),cardForm.value?cardFormPanel():null,h("input",{type:"search",placeholder:"Поиск по карточкам","aria-label":"Поиск карточек",value:cardSearch.value,onInput:(ev:Event)=>cardSearch.value=(ev.target as HTMLInputElement).value}),...filtered.map(x=>h("article",{class:"deck-surface deck-card-row",key:x.id},[h("div",{class:"deck-title"},[h("strong",x.front),h("p",{class:"hint"},x.back),x.options.length===3?h("small",{class:"hint"},"Есть тестовый вопрос"):null]),h("details",{class:"deck-menu"},[h("summary",{"aria-label":"Действия с карточкой"},"⋯"),h("div",{class:"deck-menu-items"},[deckSmallButton("Редактировать",()=>beginCardForm(x)),deckSmallButton("Удалить",()=>deletePersonalCard(x))])])])),!filtered.length?h("p",{class:"hint"},deckCards.value.length?"Ничего не найдено.":"Добавьте первую карточку."):null]);
      const settings=h("div",{class:"deck-settings"},[h("section",{class:"deck-surface"},[h("h3","Основное"),h("p",d.name),h("p",{class:"hint"},d.subject+" · "+d.grade+" класс"),deckSmallButton("Изменить",()=>beginDeckForm(d))]),deckForm.value?deckFormPanel():null,h("section",{class:"deck-surface"},[h("h3","Публикация в сообществе"),h("p",publicationLabel(d.publication_status)),h("p",{class:"hint"},"Публикуется только отдельный снимок набора после модерации. Ваши карточки и прогресс остаются личными."),h("div",{class:"deck-actions"},[deckButton(d.publication_status==="approved"?"Отправить новую версию":"Отправить на модерацию",()=>publishDeck(),!deckCards.value.length),d.publication_status&&d.publication_status!=="withdrawn"?deckSmallButton("Отозвать",()=>publishDeck(true)):null])]),h("section",{class:"deck-surface"},[h("h3","Удаление набора"),h("p",{class:"hint"},"Удаляет набор и личные карточки."),h("button",{type:"button",class:"secondary deck-danger",disabled:deckBusy.value,onClick:()=>deleteDeck(d)},"Удалить набор")])]);
      return h("div",{class:"deck-detail"},[h("div",{class:"deck-toolbar"},[deckSmallButton("← Все наборы",deckBack),h("span",{class:"deck-status"},publicationLabel(d.publication_status))]),h("div",{class:"deck-detail-title"},[h("h2",d.name),h("p",{class:"hint"},d.subject+" · "+d.grade+" класс")]),...deckFeedback(),h("div",{class:"deck-tabs","aria-label":"Разделы набора"},([["overview","Обзор"],["cards","Карточки"],["settings","Настройки"]] as const).map(([id,label])=>h("button",{type:"button",class:deckTab.value===id?"active":"","aria-pressed":deckTab.value===id,disabled:deckBusy.value,onClick:()=>{deckTab.value=id;deckForm.value=false;cardForm.value=false;}},label))),!deckLoaded.value?h("section",{class:"deck-surface"},[h("p",{class:"hint"},deckBusy.value?"Загрузка набора…":"Не удалось загрузить карточки."),!deckBusy.value?deckSmallButton("Повторить",()=>void deckAction(g=>reloadCards(g))):null]):deckTab.value==="overview"?overview:deckTab.value==="cards"?cardsView:settings]);
    }
    async function reloadCommunity(g:number){const r=await api<SharedSummary[]>("/community/decks?search="+encodeURIComponent(communitySearch.value)+"&sort="+communitySort.value+"&offset="+communityOffset.value);if(g===deckGeneration)communityRows.value=r;}
    function loadCommunity(){void deckAction(reloadCommunity);}
    function communityPanel(){return h("section",{class:"admin-import"},[...deckFeedback(),deckInput("Поиск",communitySearch.value,v=>communitySearch.value=v),h("select",{value:communitySort.value,onChange:(ev:Event)=>communitySort.value=(ev.target as HTMLSelectElement).value},[h("option",{value:"popular"},"Популярные"),h("option",{value:"new"},"Новые")]),deckButton("Найти",()=>{communityOffset.value=0;loadCommunity();}),...communityRows.value.map(x=>h("article",{class:"test-feedback",key:x.id},[h("strong",x.name),h("p",x.subject+" · "+x.grade+" класс · "+x.count+" карточек"),deckButton((x.liked?"♥ ":"♡ ")+x.likes,()=>void deckAction(async g=>{await api("/community/decks/"+x.id+"/like?value="+!x.liked,"PUT");await reloadCommunity(g);})),deckButton("Посмотреть",()=>void deckAction(async g=>{const s=await api<Snapshot>("/community/decks/"+x.id);if(g===deckGeneration)previewDeck.value=s;})),deckButton("В мои наборы",()=>void deckAction(async g=>{await api("/community/decks/"+x.id+"/copy","POST",{});if(g===deckGeneration)deckMessage.value="Независимая копия создана.";})),deckButton("Пожаловаться",()=>{const note=window.prompt("Причина жалобы");if(note?.trim())void deckAction(async g=>{await api("/community/decks/"+x.id+"/report","POST",{comment:note});if(g===deckGeneration)deckMessage.value="Жалоба отправлена.";});})])),deckButton("Назад",()=>{communityOffset.value=Math.max(0,communityOffset.value-30);loadCommunity();},communityOffset.value===0),deckButton("Далее",()=>{communityOffset.value+=30;loadCommunity();},communityRows.value.length<30),previewDeck.value?h("article",{class:"test-feedback"},[h("h3",previewDeck.value.name),deckButton("Закрыть",()=>previewDeck.value=null),...previewDeck.value.cards.map(x=>h("details",[h("summary",x.front),h("p",x.back),h("p",x.explanation)]))]):null]);}
    function loadModeration(){void deckAction(async g=>{const r=await api<ModerationRow[]>("/admin/community?offset="+moderationOffset.value);if(g===deckGeneration)moderationRows.value=r;});}
    function decideDeck(x:ModerationRow,status:string){const note=window.prompt("Обоснование решения");if(!note?.trim())return;void deckAction(async g=>{await api("/admin/community/"+x.id,"PUT",{status,revision:x.revision,note});const r=await api<ModerationRow[]>("/admin/community?offset="+moderationOffset.value);if(g===deckGeneration)moderationRows.value=r;});}
    function communityModeration(){return h("section",{class:"admin-import"},[h("h2","Модерация наборов сообщества"),...deckFeedback(),deckButton("Обновить",loadModeration),...moderationRows.value.map(x=>h("article",{class:"test-feedback",key:x.id},[h("h3",x.snapshot.name),h("p",x.status+" · версия "+x.revision),...x.snapshot.cards.map(c=>h("details",[h("summary",c.front),h("p",c.back),h("p",c.explanation),h("p",c.options.join(" · "))])),...x.reports.map(r=>h("p",{class:"error"},r)),x.status==="pending"?deckButton("Одобрить",()=>decideDeck(x,"approved")):null,x.status==="pending"?deckButton("Отклонить",()=>decideDeck(x,"rejected")):null,deckButton("Снять с публикации",()=>decideDeck(x,"withdrawn"))])),deckButton("Назад",()=>{moderationOffset.value=Math.max(0,moderationOffset.value-20);loadModeration();},moderationOffset.value===0),deckButton("Далее",()=>{moderationOffset.value+=20;loadModeration();},moderationRows.value.length<20)]);}
    watch([page,()=>profile.value?.email],([p,email])=>{if(!email)return;if(p==="decks"){if(deckId.value)void deckAction(async g=>{await reloadDecks(g);await reloadCards(g);});else loadDecks();}if(p==="community")loadCommunity();if(p==="admin"&&can("community.moderate"))loadModeration();});
    interface CollectionRow{id:string;name:string;item_ids:string[]}
    interface PlanRow{id:string;name:string;subject:string;grade:number;topics:string[];exam_date:string}
    interface PlanSummary{materials:number;pending:number;days:number;daily_target:number;exam_ready:boolean}
    const collections=ref<CollectionRow[]>([]),plans=ref<PlanRow[]>([]),planName=ref(""),planDate=ref(""),planTopics=ref<string[]>([]),planEditId=ref(""),planSummary=ref<Record<string,PlanSummary>>({});
    watch(()=>profile.value?.email,()=>{collections.value=[];plans.value=[];planSummary.value={};planEditId.value="";planName.value="";planDate.value="";planTopics.value=[];studyCollection.value="";if(profile.value)void reloadStudyTools(deckGeneration);});
    watch([selectedSubject,catalogGrade,programScope],()=>{planTopics.value=[];planEditId.value="";});
    async function reloadStudyTools(g:number){try{const [c,p]=await Promise.all([api<CollectionRow[]>("/users/collections"),api<PlanRow[]>("/users/plans")]);if(g===deckGeneration){collections.value=c;plans.value=p;}}catch{if(g===deckGeneration)deckError.value="Не удалось загрузить подборки и планы.";}}
    function createCollection(){const name=window.prompt("Название подборки");if(name?.trim())void deckAction(async g=>{await api("/users/collections","POST",{name,item_ids:[]});await reloadStudyTools(g);});}
    function addToCollection(id:string){if(!collections.value.length){const name=window.prompt("Название новой подборки");if(name?.trim())void deckAction(async g=>{await api("/users/collections","POST",{name,item_ids:[id]});await reloadStudyTools(g);});return;}const name=window.prompt("Выберите номер подборки:\n"+collections.value.map((c,i)=>(i+1)+". "+c.name).join("\n"));const c=collections.value[Number(name)-1];if(c)void deckAction(async g=>{await api("/users/collections/"+c.id+"/member","PUT",{knowledge_item_id:id,included:true});await reloadStudyTools(g);if(g===deckGeneration)studyNotice.value="Добавлено в подборку.";});}
    function collectionControls(){const c=collections.value.find(x=>x.id===studyCollection.value);return h("div",[deckButton("Новая подборка",createCollection),c?deckButton("Удалить подборку",()=>{if(window.confirm("Удалить подборку? Материалы останутся."))void deckAction(async g=>{await api("/users/collections/"+c.id,"DELETE");if(g===deckGeneration)studyCollection.value="";await reloadStudyTools(g);});}):null,...deckFeedback()]);}
    function resetTopicProgress(){if(!studyTopic.value||!window.confirm("Сбросить интервальный прогресс выбранной темы? История ответов и повторений сохранится. Общие материалы затронут все связанные темы."))return;void deckAction(async g=>{await api("/users/progress/reset","POST",{subject:selectedSubject.value,grade:catalogGrade.value,scope:programScope.value,topic:studyTopic.value,confirm:true});if(g===deckGeneration){clearStudy();void loadStats();void loadQueue();void loadMap();}});}
    function savePlan(){if(programScope.value!=="basic")return;void deckAction(async g=>{await api("/users/plans"+(planEditId.value?"/"+planEditId.value:""),planEditId.value?"PUT":"POST",{name:planName.value,subject:selectedSubject.value,grade:catalogGrade.value,topics:planTopics.value,exam_date:planDate.value});if(g===deckGeneration){planName.value="";planDate.value="";planTopics.value=[];planEditId.value="";await reloadStudyTools(g);}});}
    function startPlanExam(p:PlanRow){void deckAction(async g=>{const r=await api<TestSession>("/users/plans/"+p.id+"/exam","POST",{});if(g!==deckGeneration)return;go("exam");await nextTick();if(g!==deckGeneration)return;resetTest();testSession.value=r;});}
    function plansPanel(){return h("section",{class:"admin-import"},[h("h2","Подготовка к контрольной"),...deckFeedback(),deckInput("Название",planName.value,v=>planName.value=v),h("label",["Дата",h("input",{type:"date",value:planDate.value,onInput:(ev:Event)=>planDate.value=(ev.target as HTMLInputElement).value})]),h("p",programScope.value==="basic"?"Темы выбранного предмета и класса":"Создание плана пока доступно для базовой программы."),h("div",{class:"plan-topics"},(programScope.value==="basic"?catalog.value?.topics??[]:[]).map(t=>h("label",{class:"check-label",key:t.code},[h("input",{type:"checkbox",checked:planTopics.value.includes(t.code),onChange:(ev:Event)=>{planTopics.value=(ev.target as HTMLInputElement).checked?[...planTopics.value,t.code]:planTopics.value.filter(x=>x!==t.code);}}),t.name]))),deckButton("Сохранить план",savePlan,!planName.value.trim()||!planDate.value||!planTopics.value.length),...plans.value.map(p=>h("article",{class:"test-feedback",key:p.id},[h("strong",p.name),h("p",p.exam_date+" · "+p.grade+" класс · "+p.topics.length+" тем"),deckButton("План на день",()=>void deckAction(async g=>{const r=await api<PlanSummary>("/users/plans/"+p.id+"/summary");if(g===deckGeneration)planSummary.value={...planSummary.value,[p.id]:r};})),planSummary.value[p.id]?h("p","Материалов: "+planSummary.value[p.id].materials+" · К изучению/повторению: "+planSummary.value[p.id].pending+" · В день: "+planSummary.value[p.id].daily_target+" · "+(planSummary.value[p.id].exam_ready?"Доступна пробная контрольная":"Недостаточно вопросов")):null,deckButton("Пробная контрольная",()=>startPlanExam(p)),deckButton("Редактировать",()=>{if(programScope.value!=="basic"||p.subject!==selectedSubject.value||p.grade!==catalogGrade.value){deckError.value="Сначала выберите предмет и класс плана.";return;}planEditId.value=p.id;planName.value=p.name;planDate.value=p.exam_date;planTopics.value=[...p.topics];}),deckButton("Удалить",()=>{if(window.confirm("Удалить план?"))void deckAction(async g=>{await api("/users/plans/"+p.id,"DELETE");await reloadStudyTools(g);});})]))]);}
    interface ManagedAccount{id:string;email:string|null;status:string;roles:string[];verified:boolean}
    interface AccountStatistics{total:number;active:number;pending:number;blocked:number;verified:number;new_24h:number;new_7d:number;new_30d:number;login_7d:number;login_30d:number;vk_linked:number;with_live_session:number;learning_7d:number;grades:{grade:number;count:number}[];sampled_at:string}
    interface EditableMaterial{id:string;external_id:string;title:string;description:string;kind:string;subject:string;status:string;revision:number;difficulty:number;quarantined:boolean;attributes:{year?:number};topics?:string[];grades?:number[];sources?:{external_id:string;locator:string}[]}
    const accountRows=ref<ManagedAccount[]>([]),accountSearch=ref(""),accountOffset=ref(0),accountTotal=ref(0),accountStatus=ref("all"),accountGrade=ref(""),accountStats=ref<AccountStatistics|null>(null),accountBusy=ref(false),accountError=ref(""),materialRows=ref<EditableMaterial[]>([]),materialSearch=ref(""),materialOffset=ref(0),materialId=ref(""),materialSubject=ref("history"),materialRevision=ref(0),materialKind=ref("event"),materialTitle=ref(""),materialDesc=ref(""),materialYear=ref(""),materialDifficulty=ref(1),materialStatus=ref("draft"),materialGrade=ref(7),materialTopic=ref(""),materialSource=ref(""),materialLocator=ref(""),materialReason=ref(""),qualityResult=ref<{duplicate_titles:{title:string;count:number}[];missing_sources:{id:string;title:string}[]}|null>(null);
    watch(()=>profile.value?.email,()=>{accountRows.value=[];accountSearch.value="";accountOffset.value=0;accountTotal.value=0;accountStatus.value="all";accountGrade.value="";accountStats.value=null;accountBusy.value=false;accountError.value="";materialRows.value=[];materialSearch.value="";materialOffset.value=0;resetMaterial();qualityResult.value=null;});
    async function reloadAccounts(g:number){
      const params=new URLSearchParams({search:accountSearch.value,offset:String(accountOffset.value),status:accountStatus.value});
      if(accountGrade.value)params.set("grade",accountGrade.value);
      const [r,stats]=await Promise.all([api<{total:number;rows:ManagedAccount[]}>("/admin/accounts/directory?"+params),api<AccountStatistics>("/admin/accounts/statistics")]);
      if(g===deckGeneration&&profile.value?.is_admin){accountRows.value=r.rows;accountTotal.value=r.total;accountStats.value=stats;}
    }
    async function accountAction(fn:(g:number)=>Promise<void>){if(accountBusy.value||!profile.value?.is_admin)return;const g=deckGeneration;accountBusy.value=true;accountError.value="";try{await fn(g);}catch(e){if(g===deckGeneration){accountRows.value=[];accountStats.value=null;accountTotal.value=0;accountError.value=e instanceof Error?e.message:"Не удалось загрузить пользователей.";}}finally{if(g===deckGeneration)accountBusy.value=false;}}
    function loadAccounts(){void accountAction(reloadAccounts);}
    watch([page,()=>profile.value?.is_admin],([p,admin])=>{if(p==="admin"&&admin)loadAccounts();if(!admin){accountRows.value=[];accountStats.value=null;accountTotal.value=0;}});
    function manageUser(a:ManagedAccount,action:string){if(!window.confirm("Выполнить действие для "+("аккаунта "+a.id.slice(0,8))+"?"))return;void accountAction(async g=>{await api("/admin/accounts/"+a.id,"PUT",{action});await reloadAccounts(g);});}
    function accountButton(label:string,action:()=>void,disabled=false){return h("button",{type:"button",class:"secondary",disabled:accountBusy.value||disabled,onClick:action},label);}
    function accountsPanel(){const st=accountStats.value;const fmt=(v:string|null)=>v?new Date(v).toLocaleString("ru-RU"):"—";const statuses:Record<string,string>={active:"Активен",pending:"Ожидает подтверждения",blocked:"Заблокирован"};
      const metrics=st?[["Всего пользователей",st.total],["Активные аккаунты",st.active],["Ожидают подтверждения",st.pending],["Заблокированы",st.blocked],["Email подтверждён",st.verified],["Новые за 24 часа",st.new_24h],["Новые за 7 дней",st.new_7d],["Новые за 30 дней",st.new_30d],["Входили за 7 дней",st.login_7d],["Входили за 30 дней",st.login_30d],["Учились за 7 дней",st.learning_7d],["Привязан VK ID",st.vk_linked],["С действующей сессией",st.with_live_session]]:[]; 
      return h("section",{class:"admin-import account-directory"},[h("h2","Пользователи"),accountButton("Обновить статистику",loadAccounts),accountError.value?h("p",{class:"error",role:"alert"},accountError.value):null,accountBusy.value?h("p",{role:"status"},"Загрузка пользователей…"):null,
      st?h("div",[h("div",{class:"account-metrics"},metrics.map(([label,value])=>h("div",{class:"goal-card",key:String(label)},[h("span",{class:"hint"},String(label)),h("strong",{class:"big-number"},String(value))]))),h("p",{class:"hint"},"Без удалённых аккаунтов. Активность обучения — ответы или оценки карточек за последние 7 суток. Действующая сессия не означает онлайн."),h("h3","Распределение по классам"),h("div",{class:"account-grades"},Array.from({length:7},(_,i)=>{const count=st.grades.find(x=>x.grade===i+5)?.count??0;return h("div",{key:i},[h("span",(i+5)+" класс"),h("progress",{max:Math.max(1,st.total),value:count,"aria-label":(i+5)+" класс"}),h("strong",String(count))]);})),h("p",{class:"hint"},"Обновлено: "+fmt(st.sampled_at))]):null,
      h("h3","Список пользователей"),h("form",{class:"account-filters",onSubmit:(e:Event)=>{e.preventDefault();accountOffset.value=0;loadAccounts();}},[deckInput("Точный email пользователя",accountSearch.value,v=>accountSearch.value=v),h("label",["Статус аккаунта",h("select",{value:accountStatus.value,onChange:(e:Event)=>accountStatus.value=(e.target as HTMLSelectElement).value},[h("option",{value:"all"},"Все"),...Object.entries(statuses).map(([v,n])=>h("option",{value:v},n))])]),h("label",["Класс изучаемых материалов",h("select",{value:accountGrade.value,onChange:(e:Event)=>accountGrade.value=(e.target as HTMLSelectElement).value},[h("option",{value:""},"Все классы"),...Array.from({length:7},(_,i)=>h("option",{value:String(i+5)},String(i+5)))])]),h("button",{type:"submit",disabled:accountBusy.value},"Найти пользователей")]),
      h("p",{class:"hint"},"Найдено: "+accountTotal.value+(accountRows.value.length?" · "+(accountOffset.value+1)+"–"+(accountOffset.value+accountRows.value.length):"")),!accountBusy.value&&!accountRows.value.length?h("p","Нет пользователей по выбранным условиям."):null,
      ...accountRows.value.map(a=>h("article",{class:"test-feedback account-row",key:a.id},[h("strong","Аккаунт "+a.id.slice(0,8)),h("p",a.email??"Email отсутствует"),h("p",{class:"hint"},(statuses[a.status]??a.status)+" · "+(a.roles.join(", ")||"Без дополнительных ролей")),h("p",{class:"hint"},a.verified?"Email подтверждён":"Email не подтверждён"),a.roles.includes("admin")?null:h("div",{class:"account-actions"},[accountButton(a.status==="blocked"?"Разблокировать":"Заблокировать",()=>manageUser(a,a.status==="blocked"?"unblock":"block"),!["active","blocked"].includes(a.status)),accountButton("Завершить сессии",()=>manageUser(a,"revoke_sessions"))])])),
      h("div",{class:"account-actions"},[accountButton("Назад",()=>{accountOffset.value=Math.max(0,accountOffset.value-50);loadAccounts();},accountOffset.value===0),accountButton("Далее",()=>{accountOffset.value+=50;loadAccounts();},accountOffset.value+50>=accountTotal.value)])]);}
    function resetMaterial(){materialId.value="";materialSubject.value=selectedSubject.value||"history";materialRevision.value=0;materialKind.value="event";materialTitle.value="";materialDesc.value="";materialYear.value="";materialDifficulty.value=1;materialStatus.value="draft";materialGrade.value=7;materialTopic.value="";materialSource.value="";materialLocator.value="";materialReason.value="";}
    async function reloadMaterials(g:number){const r=await api<EditableMaterial[]>("/admin/content/items?search="+encodeURIComponent(materialSearch.value)+"&offset="+materialOffset.value);if(g===deckGeneration&&can("content.publish"))materialRows.value=r;}
    function loadMaterials(){void deckAction(reloadMaterials);}
    function editMaterial(m:EditableMaterial){void deckAction(async g=>{const r=await api<EditableMaterial>("/admin/content/items/"+m.id);if(g!==deckGeneration)return;materialId.value=r.external_id;materialSubject.value=r.subject;materialRevision.value=r.revision;materialKind.value=r.kind;materialTitle.value=r.title;materialDesc.value=r.description;materialYear.value=r.attributes.year===undefined?"":String(r.attributes.year);materialDifficulty.value=r.difficulty;materialStatus.value=r.status;materialGrade.value=r.grades?.[0]??7;materialTopic.value=r.topics?.[0]??"";materialSource.value=r.sources?.[0]?.external_id??"";materialLocator.value=r.sources?.[0]?.locator??"";materialReason.value="";});}
    function saveMaterial(){void deckAction(async g=>{const id=materialId.value||"web-"+crypto.randomUUID();await api("/admin/content/items/"+encodeURIComponent(id),"PUT",{subject:materialSubject.value,kind:materialKind.value,title:materialTitle.value,description:materialDesc.value,year:materialYear.value?Number(materialYear.value):null,difficulty:materialDifficulty.value,status:materialStatus.value,grade:materialGrade.value,topic:materialTopic.value,source:materialSource.value,locator:materialLocator.value,reason:materialReason.value,revision:materialRevision.value});if(g!==deckGeneration)return;resetMaterial();deckMessage.value="Материал сохранён.";await reloadMaterials(g);void loadCatalog();});}
    function quarantineMaterial(m:EditableMaterial){const reason=window.prompt("Причина изменения карантина");if(!reason?.trim())return;void deckAction(async g=>{await api("/admin/content/items/"+m.id+"/quarantine","PUT",{quarantined:!m.quarantined,reason});await reloadMaterials(g);});}
    function editorPanel(){return h("section",{class:"admin-import"},[h("h2","Редактор официального контента"),...deckFeedback(),deckInput("Поиск",materialSearch.value,v=>materialSearch.value=v),deckButton("Найти",()=>{materialOffset.value=0;loadMaterials();}),...materialRows.value.map(m=>h("article",{class:"test-feedback",key:m.id},[h("strong",m.title),h("p",m.external_id+" · "+m.status+(m.quarantined?" · карантин":"")),deckButton("Редактировать",()=>editMaterial(m)),deckButton("Ручные карточки и вопросы",()=>openManual(m)),deckButton("Ревизии",()=>openRevisions(m)),deckButton(m.quarantined?"Снять карантин":"В карантин",()=>quarantineMaterial(m))])),deckButton("Назад",()=>{materialOffset.value=Math.max(0,materialOffset.value-50);loadMaterials();},materialOffset.value===0),deckButton("Далее",()=>{materialOffset.value+=50;loadMaterials();},materialRows.value.length<50),h("h3",materialRevision.value?"Редактирование "+materialId.value:"Новый материал"),h("label",["Предмет",h("select",{value:materialSubject.value,disabled:!!materialRevision.value,onChange:(ev:Event)=>materialSubject.value=(ev.target as HTMLSelectElement).value},subjects.value.map(s=>h("option",{value:s.code},s.name)))]),h("label",["Тип",h("select",{value:materialKind.value,disabled:!!materialRevision.value,onChange:(e:Event)=>{materialKind.value=(e.target as HTMLSelectElement).value;if(materialKind.value!=="event")materialYear.value="";}},["event","term","person","phenomenon","period","document","organization","cause_consequence","geography"].map(x=>h("option",{value:x},x)))]),deckInput("Название",materialTitle.value,v=>materialTitle.value=v,240),deckText("Описание",materialDesc.value,v=>materialDesc.value=v,10000),materialKind.value==="event"?deckInput("Год (отрицательный до н. э.)",materialYear.value,v=>materialYear.value=v,5):null,h("label",["Сложность",h("input",{type:"number",min:1,max:5,value:materialDifficulty.value,onInput:(e:Event)=>materialDifficulty.value=Number((e.target as HTMLInputElement).value)})]),h("label",["Статус",h("select",{value:materialStatus.value,onChange:(e:Event)=>materialStatus.value=(e.target as HTMLSelectElement).value},["draft","published","archived"].map(x=>h("option",{value:x},x)))]),h("label",["Класс",h("input",{type:"number",min:5,max:11,value:materialGrade.value,onInput:(e:Event)=>materialGrade.value=Number((e.target as HTMLInputElement).value)})]),deckInput("Код темы",materialTopic.value,v=>materialTopic.value=v,96),deckInput("Код существующего источника",materialSource.value,v=>materialSource.value=v,128),deckInput("Раздел / страницы источника",materialLocator.value,v=>materialLocator.value=v,500),deckText("Причина изменения",materialReason.value,v=>materialReason.value=v,500),deckButton("Сохранить материал",saveMaterial,!materialTitle.value.trim()||!materialDesc.value.trim()||!materialReason.value.trim()||!materialTopic.value.trim()||!materialSource.value.trim()||!materialLocator.value.trim()),deckButton("Новый материал",resetMaterial),manualPanel(),revisionPanel(),coveragePanel(),h("h3","Контроль качества"),deckButton("Проверить базу",()=>void deckAction(async g=>{const r=await api<{duplicate_titles:{title:string;count:number}[];missing_sources:{id:string;title:string}[]}>("/admin/content/quality");if(g===deckGeneration)qualityResult.value=r;})),qualityResult.value?h("div",[h("p","Повторяющиеся названия: "+qualityResult.value.duplicate_titles.length),...qualityResult.value.duplicate_titles.map(x=>h("p",x.title+" · "+x.count)),h("p","Без источников: "+qualityResult.value.missing_sources.length),...qualityResult.value.missing_sources.map(x=>h("p",x.title))]):null]);}
    interface ManualData{card:{front:string;back:string;explanation:string}|null;question:{prompt:string;options:string[];correct_index:number;explanation:string}|null}
    interface RevisionRow{revision:number;semantic_revision:number;change_type:string;change_reason:string;created_at:string;snapshot:object}
    interface CoverageRow{code:string;name:string;materials:number;types:Record<string,number>;questions_up_to_10:number;exam_ready:boolean}
    const manualItem=ref<EditableMaterial|null>(null),manualFront=ref(""),manualBack=ref(""),manualExplanation=ref(""),manualPrompt=ref(""),manualOptions=ref(""),manualCorrect=ref(0),manualQuestionExplain=ref(""),manualReason=ref(""),revisionItem=ref<EditableMaterial|null>(null),revisionRows=ref<RevisionRow[]>([]),revisionOffset=ref(0),coverageRows=ref<CoverageRow[]>([]);
    watch(()=>profile.value?.email,()=>{manualItem.value=null;manualFront.value="";manualBack.value="";manualExplanation.value="";manualPrompt.value="";manualOptions.value="";manualQuestionExplain.value="";manualReason.value="";revisionItem.value=null;revisionRows.value=[];coverageRows.value=[];});
    function openManual(m:EditableMaterial){void deckAction(async g=>{const r=await api<ManualData>("/admin/content/items/"+m.id+"/manual");if(g!==deckGeneration)return;manualItem.value=m;manualFront.value=r.card?.front??"";manualBack.value=r.card?.back??"";manualExplanation.value=r.card?.explanation??"";manualPrompt.value=r.question?.prompt??"";manualOptions.value=r.question?.options.join("\n")??"";manualCorrect.value=r.question?.correct_index??0;manualQuestionExplain.value=r.question?.explanation??"";manualReason.value="";});}
    function saveManual(){const m=manualItem.value;if(!m)return;void deckAction(async g=>{await api("/admin/content/items/"+m.id+"/manual","PUT",{revision:m.revision,reason:manualReason.value,card:manualFront.value||manualBack.value?{front:manualFront.value,back:manualBack.value,explanation:manualExplanation.value}:null,question:manualPrompt.value?{prompt:manualPrompt.value,options:manualOptions.value.split("\n").map(x=>x.trim()).filter(Boolean),correct_index:manualCorrect.value,explanation:manualQuestionExplain.value}:null});if(g===deckGeneration){manualItem.value=null;await reloadMaterials(g);}});}
    function manualPanel(){return manualItem.value?h("article",{class:"test-feedback"},[h("h3","Ручные материалы: "+manualItem.value.title),h("p",{class:"hint"},"Пустые поля возвращают автоматический режим. Для вопроса нужны четыре уникальных варианта."),deckText("Лицевая сторона",manualFront.value,v=>manualFront.value=v),deckText("Обратная сторона",manualBack.value,v=>manualBack.value=v),deckText("Пояснение карточки",manualExplanation.value,v=>manualExplanation.value=v),deckText("Вопрос",manualPrompt.value,v=>manualPrompt.value=v),deckText("Четыре варианта, по строке",manualOptions.value,v=>manualOptions.value=v,8000),h("label",["Номер правильного варианта",h("select",{value:manualCorrect.value,onChange:(ev:Event)=>manualCorrect.value=Number((ev.target as HTMLSelectElement).value)},[0,1,2,3].map(i=>h("option",{value:i},String(i+1))))]),deckText("Пояснение вопроса",manualQuestionExplain.value,v=>manualQuestionExplain.value=v),deckText("Причина",manualReason.value,v=>manualReason.value=v,500),deckButton("Сохранить",saveManual,!manualReason.value.trim()),deckButton("Отмена",()=>manualItem.value=null)]):null;}
    function openRevisions(m:EditableMaterial,offset=0){void deckAction(async g=>{const r=await api<RevisionRow[]>("/admin/content/items/"+m.id+"/revisions?offset="+offset);if(g===deckGeneration){revisionItem.value=m;revisionRows.value=r;revisionOffset.value=offset;}});}
    function revisionPanel(){const m=revisionItem.value;return m?h("article",{class:"test-feedback"},[h("h3","Ревизии: "+m.title),...revisionRows.value.map(r=>h("details",[h("summary","Версия "+r.revision+" / смысловая "+r.semantic_revision+" · "+r.change_type),h("p",r.change_reason),h("p",new Date(r.created_at).toLocaleString("ru-RU")),h("pre",{class:"revision-json"},JSON.stringify(r.snapshot,null,2))])),deckButton("Назад",()=>openRevisions(m,Math.max(0,revisionOffset.value-30)),revisionOffset.value===0),deckButton("Далее",()=>openRevisions(m,revisionOffset.value+30),revisionRows.value.length<30),deckButton("Закрыть",()=>revisionItem.value=null)]):null;}
    function coveragePanel(){return h("section",[h("h3","Покрытие учебной программы"),deckButton("Проверить выбранный класс и предмет",()=>void deckAction(async g=>{const r=await api<CoverageRow[]>("/admin/content/coverage?subject="+encodeURIComponent(selectedSubject.value)+"&grade="+catalogGrade.value);if(g===deckGeneration)coverageRows.value=r;})),...coverageRows.value.map(r=>h("article",{class:"test-feedback"},[h("strong",r.name),h("p","Материалов: "+r.materials+" · Вопросов: "+r.questions_up_to_10+"/10 · "+(r.exam_ready?"Контрольная доступна":"Недостаточно")),h("p",Object.entries(r.types).map(([k,v])=>k+": "+v).join(" · "))]))]);}
    interface AdminSubject{code:string;name:string;description:string|null;status:string;sort_order:number}
    interface AdminTopic extends AdminSubject{parent_code:string|null;grades:number[]}
    const adminSubjects=ref<AdminSubject[]>([]),adminTopics=ref<AdminTopic[]>([]),structureSubject=ref(""),structureCode=ref(""),structureName=ref(""),structureDesc=ref(""),structureStatus=ref("draft"),structureOrder=ref(0),structureParent=ref(""),structureGrades=ref<number[]>([]),structureKind=ref<"subject"|"topic">("subject");
    watch(()=>profile.value?.email,()=>{adminSubjects.value=[];adminTopics.value=[];structureSubject.value="";resetStructure("subject");});
    function resetStructure(kind:"subject"|"topic"){structureKind.value=kind;structureCode.value="";structureName.value="";structureDesc.value="";structureStatus.value="draft";structureOrder.value=0;structureParent.value="";structureGrades.value=[];}
    async function reloadStructure(g:number){const r=await api<AdminSubject[]>("/admin/content/subjects");if(g!==deckGeneration)return;adminSubjects.value=r;if(structureSubject.value){const t=await api<AdminTopic[]>("/admin/content/subjects/"+encodeURIComponent(structureSubject.value)+"/topics");if(g===deckGeneration)adminTopics.value=t;}else adminTopics.value=[];}
    function editStructure(r:AdminSubject|AdminTopic,kind:"subject"|"topic"){resetStructure(kind);structureCode.value=r.code;structureName.value=r.name;structureDesc.value=r.description??"";structureStatus.value=r.status;structureOrder.value=r.sort_order;if("grades" in r){structureParent.value=r.parent_code??"";structureGrades.value=[...r.grades];}}
    function saveStructure(){const code=structureCode.value.trim(),kind=structureKind.value;if(!code||!structureName.value.trim())return;void deckAction(async g=>{const data={name:structureName.value,description:structureDesc.value,status:structureStatus.value,sort_order:structureOrder.value};if(kind==="subject")await api("/admin/content/subjects/"+encodeURIComponent(code),"PUT",data);else await api("/admin/content/subjects/"+encodeURIComponent(structureSubject.value)+"/topics/"+encodeURIComponent(code),"PUT",{...data,parent_code:structureParent.value||null,grades:structureGrades.value});if(g===deckGeneration){resetStructure(kind);await reloadStructure(g);void loadCatalog();deckMessage.value="Сохранено.";}});}
    function structurePanel(){return h("section",{class:"admin-import"},[h("h2","Предметы и дерево тем"),...deckFeedback(),deckButton("Обновить",()=>void deckAction(reloadStructure)),...adminSubjects.value.map(s=>h("article",{class:"test-feedback",key:s.code},[h("strong",s.name+" · "+s.status),deckButton("Изменить",()=>editStructure(s,"subject")),deckButton("Темы",()=>{structureSubject.value=s.code;resetStructure("topic");void deckAction(reloadStructure);})])),structureSubject.value?h("div",[h("h3","Темы: "+structureSubject.value),...adminTopics.value.map(t=>h("article",{class:"test-feedback",key:t.code},[h("strong",t.name),h("p",t.code+" · "+t.status+" · "+(t.parent_code??"корень")+" · "+t.grades.join(", ")),deckButton("Изменить",()=>editStructure(t,"topic"))])),deckButton("Новая тема",()=>resetStructure("topic"))]):null,deckButton("Новый предмет",()=>resetStructure("subject")),h("h3",structureKind.value==="subject"?"Предмет":"Тема"),deckInput("Стабильный код",structureCode.value,v=>structureCode.value=v,96),deckInput("Название",structureName.value,v=>structureName.value=v,200),deckText("Описание",structureDesc.value,v=>structureDesc.value=v),h("label",["Статус",h("select",{value:structureStatus.value,onChange:(ev:Event)=>structureStatus.value=(ev.target as HTMLSelectElement).value},["draft","published","archived"].map(s=>h("option",{value:s},s)))]),h("label",["Порядок",h("input",{type:"number",min:0,max:1000000,value:structureOrder.value,onInput:(ev:Event)=>structureOrder.value=Number((ev.target as HTMLInputElement).value)})]),structureKind.value==="topic"?h("div",[h("label",["Родитель",h("select",{value:structureParent.value,onChange:(ev:Event)=>structureParent.value=(ev.target as HTMLSelectElement).value},[h("option",{value:""},"Корень"),...adminTopics.value.filter(t=>t.code!==structureCode.value).map(t=>h("option",{value:t.code},t.name))])]),...Array.from({length:7},(_,i)=>i+5).map(n=>h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:structureGrades.value.includes(n),onChange:(ev:Event)=>structureGrades.value=(ev.target as HTMLInputElement).checked?[...structureGrades.value,n]:structureGrades.value.filter(x=>x!==n)}),n+" класс"]))]):null,deckButton("Сохранить",saveStructure,!structureCode.value.trim()||!structureName.value.trim()||(structureKind.value==="topic"&&!structureSubject.value))]);}
    function releasePanel(){const v=health.value?.version;return h("section",{class:"admin-release","aria-label":"Версия приложения"},[h("div",[h("span",{class:"hint"},"Версия приложения"),h("code",{"data-testid":"release-version",title:v??""},v?.slice(0,12)??"Недоступна")]),v&&v.length>12?h("details",[h("summary","Полный SHA"),h("code",{"data-testid":"release-sha"},v)]):null,h("button",{type:"button",class:"secondary",onClick:()=>void refreshRelease()},"Обновить версию")]);}
    async function refreshRelease(){try{health.value=await api<Health>("/health");}catch{health.value=null;}}
    interface CoverageMetric {covered:number|null;total:number|null;percent:number|null}
    interface CurriculumCoverageRow {subject:string;grade:number;catalog_topics:number;published_materials:number;reference_version:string|null;source_url:string|null;structure:CoverageMetric;knowledge:CoverageMetric;functionality:CoverageMetric;editorial:CoverageMetric;mapped_topic_population?:CoverageMetric;sections:{id:string;name:string;state:string;mapped_topics:CoverageMetric;populated_topics:CoverageMetric;missing_codes:string[];empty_codes:string[]}[]}
    const curriculumCoverageRows=ref<CurriculumCoverageRow[]>([]), coverageBusy=ref(false), coverageError=ref("");
    let coverageGeneration=0;
    watch(()=>profile.value?.email,()=>{coverageGeneration++;curriculumCoverageRows.value=[];coverageBusy.value=false;coverageError.value="";});
    watch(()=>can("content.import"),value=>{if(!value){coverageGeneration++;curriculumCoverageRows.value=[];coverageBusy.value=false;coverageError.value="";}});
    async function loadCoverage(){
      if(coverageBusy.value||!can("content.import"))return;
      const gen=++coverageGeneration;coverageBusy.value=true;coverageError.value="";
      try{const rows=await api<CurriculumCoverageRow[]>("/admin/curriculum-coverage");if(gen===coverageGeneration&&can("content.import"))curriculumCoverageRows.value=rows;}
      catch{if(gen===coverageGeneration)coverageError.value="Не удалось загрузить отчёт покрытия.";}
      finally{if(gen===coverageGeneration)coverageBusy.value=false;}
    }
    function curriculumCoveragePanel(){
      const names:Record<string,string>={history:"История",mathematics:"Математика",russian:"Русский язык",geography:"География",physics:"Физика"};
      const ratio=(m:CoverageMetric)=>m.total===null||m.total===0?"Не оценено":m.covered+" / "+m.total;
      return h("section",{class:"settings-card"},[
        h("h2","Покрытие учебной программы"),
        h("p",{class:"hint"},"Количество опубликованных материалов не равно полноте курса. Без проверенного эталона процент не рассчитывается."),
        h("button",{type:"button",disabled:coverageBusy.value,onClick:()=>void loadCoverage()},coverageBusy.value?"Загрузка…":"Обновить отчёт"),
        coverageError.value?h("p",{role:"alert",class:"error"},coverageError.value):null,
        ...curriculumCoverageRows.value.map(row=>h("details",{key:row.subject+":"+row.grade},[
          h("summary",row.grade+" класс · "+(names[row.subject]??row.subject)+" · "+row.published_materials+" материалов"),
          h("p","Узлов каталога: "+row.catalog_topics),
          h("p",{class:"hint"},"Структура: "+ratio(row.structure)+" · Знания: "+ratio(row.knowledge)+" · Режимы: "+ratio(row.functionality)+" · Редактура: "+ratio(row.editorial)),
          row.source_url?h("p",[h("a",{href:row.source_url,target:"_blank",rel:"noopener noreferrer"},"Эталон ФРП "+row.reference_version)]):null,
          row.mapped_topic_population?h("p","Наполненные сопоставленные узлы: "+ratio(row.mapped_topic_population)+" (не процент программы)"):null,
          ...row.sections.map(s=>h("div",{key:s.id},[
            h("strong",s.name),h("p",{class:"hint"},"Узлы: "+ratio(s.mapped_topics)+" · С материалами: "+ratio(s.populated_topics)),
            s.state==="not_assessed"?h("p",{class:"hint"},"Не оценено: региональный или ещё не сопоставленный раздел."):null,
            s.missing_codes.length?h("p","Отсутствуют: "+s.missing_codes.join(", ")):null,
            s.empty_codes.length?h("p","Нет материалов: "+s.empty_codes.join(", ")):null
          ]))
        ]))
      ]);
    }
    function adminPanel(){return h("div",{class:"admin-grid"},[releasePanel(),can("content.import")?curriculumCoveragePanel():null,profile.value?.is_admin?accountsPanel():null,can("content.publish")?structurePanel():null,can("content.publish")?editorPanel():null,can("community.moderate")?communityModeration():null,profile.value?.is_admin?h("button",{type:"button",class:"secondary",onClick:()=>go("rbac")},"Роли и права доступа (RBAC)"):null,can("reports.view")?reportsPanel():null,can("content.import")?h("section",{class:"admin-import"},[
        h("h2","Управление учебным контентом"),
        h("p",{class:"hint"},"ZIP до 2 МиБ; manifest.json и CSV в корне архива. Проверка не изменяет учебные материалы."),
        h("label",["ZIP-архив",h("input",{type:"file",accept:".zip,application/zip",disabled:importing.value,onChange:(e:Event)=>{resetImport();const file=(e.target as HTMLInputElement).files?.[0]??null;importFile.value=file&&file.size<=2*1024*1024?file:null;if(file&&!importFile.value)importError.value="Архив превышает 2 МиБ.";}})]),
        can("content.publish")?h("label",{class:"check-label"},[h("input",{type:"checkbox",checked:publish.value,disabled:importing.value,onChange:(e:Event)=>{resetImport();publish.value=(e.target as HTMLInputElement).checked;}}),"Разрешить публикацию и изменение опубликованных материалов"]):h("p",{class:"hint"},"Доступен только импорт черновиков."),
        h("button",{type:"button",disabled:!importFile.value||importing.value,onClick:()=>void runImport("dry-run")},"Проверить данные"),
        h("button",{type:"button",disabled:!preview.value||importing.value,onClick:()=>{if(window.confirm("Применить проверенный архив к базе?"))void runImport("upsert");}},"Выполнить импорт"),
        importing.value?h("p",{role:"status"},"Обработка архива…"):null,
        importError.value?h("p",{role:"alert",class:"error"},importError.value):null,
        result.value?h("article",{class:"import-report"},[h("h3",result.value.status==="success"?"Успешно":"Импорт отклонён"),h("p",result.value.import_mode==="dry-run"?"Предварительная проверка":"Запись в базу"),result.value.error?h("p",{class:"error"},result.value.error):null,h("p","Добавлено: "+(result.value.counts.inserted??0)+" · Обновлено: "+(result.value.counts.updated??0)+" · Без изменений: "+(result.value.counts.unchanged??0)),h("p",{class:"hint"},"Счётчики включают справочники и связи.")]):null,
        h("h3","Последние импорты"),h("button",{type:"button",disabled:importing.value,onClick:()=>void loadHistory()},"Обновить журнал"),
        h("ul",{class:"import-history"},history.value.map(j=>h("li",{key:j.id},[h("strong",j.import_mode==="dry-run"?"Проверка":"Импорт"),h("p",new Date(j.created_at).toLocaleString("ru-RU")+" · "+(j.status==="success"?"Успешно":"Ошибка")),h("p",{class:"hint"},"SHA-256: "+j.file_checksum.slice(0,12)+"…"),j.error?h("p",{class:"error"},j.error):null])))
      ]):null,can("audit.view")?auditPanel():null,can("system.monitor")?h("details",[h("summary","Технический статус"),h("section",[
        h("div",["Backend",h("strong",health.value?.status??"—")]),
        h("div",["PostgreSQL",h("strong",health.value?.database??"—")]),
        profile.value?h("div",["Размер БД",h("strong",dbSize.value===null?"—":(dbSize.value/1048576).toLocaleString("ru-RU",{maximumFractionDigits:2})+" МиБ")]):null,
        h("div",["Схема БД",h("code",health.value?.schema_revision??"—")]),
        h("div",["Версия",h("code",health.value?.version?.slice(0,12)??"—")])
      ]),hostPanel(),button("Обновить статус",()=>{void refresh();void loadDbSize();void loadMonitoring();})]):null]);}
    function mobileItem(p:Page,label:string,group:Page[],icon=p){const selected=group.includes(page.value);return h("button",{type:"button",class:["nav-item",selected?"selected":""],"aria-current":selected?"page":undefined,onClick:()=>{if(!selected)go(p);}},[glyph(icon),h("span",label)]);}
    function sectionSwitch(items:{page:Page;label:string}[]){return h("nav",{class:"deck-tabs section-switch","aria-label":"Подразделы"},items.map(item=>h("button",{type:"button",class:page.value===item.page?"active":"","aria-current":page.value===item.page?"page":undefined,disabled:deckBusy.value||testBusy.value,onClick:()=>go(item.page)},item.label)));}
    function navItem(p:Page){return h("button",{type:"button",class:["nav-item",page.value===p?"selected":""],"aria-current":page.value===p?"page":undefined,onClick:()=>go(p)},[glyph(p),h("span",pageLabels[p])]);}
    function modeTile(p:Page,kicker:string,desc:string,color:string){return h("button",{type:"button",class:["mode-tile",color],onClick:()=>go(p)},[
      h("span",{class:"tile-icon"},[glyph(p)]),h("span",{class:"tile-kicker"},kicker),h("strong",pageLabels[p]),h("span",{class:"tile-desc"},desc),h("span",{class:"tile-action"},["Начать",glyph("arrow")])
    ]);}
    function dashboard(){
      const q=dailyQueue.value;
      const display=profile.value?.display_name??"";
      const count=q?Math.min(100,Math.round(100*q.reviewed_today/q.daily_limit)):0;
      return h("div",{class:"dashboard"},[
        h("section",{class:"hero"},[h("div",{class:"hero-copy"},[h("p",{class:"eyebrow"},"ТВОЙ УЧЕБНЫЙ ДЕНЬ"),h("h2","Привет, "+display+"!"),h("p","Маленькие шаги каждый день — большие знания."),h("button",{type:"button",class:"hero-button",onClick:()=>{studyMode.value="today";go("study");}},"Повторить сегодня")]),h("div",{class:"hero-decoration","aria-hidden":"true"},[h("span","Z"),h("span","✦")])]),
        h("section",{class:"dashboard-section"},[h("h2","Как будем учиться?"),h("div",{class:"mode-grid"},[
          modeTile("study","01 · ЗАПОМНИ","Карточки, интервальные повторения и избранное.","tile-purple"),
          modeTile("training","02 · ПОТРЕНИРУЙСЯ","Сколько угодно вопросов с объяснениями.","tile-teal"),
          modeTile("exam","03 · ПРОВЕРЬ СЕБЯ","10 вопросов и итоговая оценка.","tile-orange")
        ])]),
        h("section",{class:"dashboard-section"},[h("h2","Мой день"),q?h("div",{class:"today-grid"},[
          h("article",{class:"goal-card"},[h("p",{class:"eyebrow"},"ДНЕВНАЯ ЦЕЛЬ"),h("strong",{class:"big-number"},q.reviewed_today+" / "+q.daily_limit),h("progress",{max:100,value:count,"aria-label":"Дневная цель"}),h("p",{class:"hint"},q.available_now+" материалов доступны сейчас")]),
          h("article",{class:"goal-card"},[h("p",{class:"eyebrow"},"ПОВТОРЕНИЯ"),h("strong",{class:"big-number"},String(q.overdue+q.due+q.changed+q.error)),h("p",{class:"hint"},q.later_today+" позже сегодня")]),
          h("article",{class:"goal-card"},[h("p",{class:"eyebrow"},"ИЗБРАННОЕ"),h("strong",{class:"big-number"},String(q.favorites)),h("button",{type:"button",class:"secondary",onClick:()=>{studyMode.value="favorites";go("study");}},"Открыть избранное")])
        ]):h("p",{class:"hint"},queueError.value||"Загрузка учебного плана…")]),
        plansPanel(),h("button",{type:"button",class:"secondary",onClick:()=>go("progress")},"Посмотреть мой прогресс")
      ]);
    }
    return () => {
      if(!ready.value||!profile.value){
        return h("main",{class:"auth-shell"},[
          h("div",{class:"auth-brand"},[h("span",{class:"brand-mark"},"Z"),h("strong","Zubrika")]),
          h("section",{class:"auth-card"},[h("p",{class:"eyebrow"},"УЧИСЬ В СВОЁМ ТЕМПЕ"),h("h1","Знания остаются с тобой."),!ready.value?h("p",{role:"status"},"Загрузка…"):!enabled.value?h("p","Регистрация пока не активирована для этого окружения."):authPanel(),...alertPanel()])
        ]);
      }
      const p=allowedPage(page.value)?page.value:"home";
      const focused=(p==="study"&&activeStudy())||((p==="training"||p==="exam")&&activeTest())||(p==="decks"&&(!!privateRound.value||!!deckRound.value[deckRoundIndex.value]));
      const nav:Page[]=["home","study","training","exam","progress","decks","community","profile"];if(canManage())nav.push("admin");if(profile.value.is_admin)nav.push("rbac");
      return h("div",{class:"app-shell"},[
        h("a",{class:"skip-link",href:"#page-title",onClick:(e:Event)=>{e.preventDefault();document.getElementById("page-title")?.focus();}},"К основному содержанию"),
        h("aside",{class:"sidebar"},[
          h("button",{class:"brand",type:"button",onClick:()=>go("home")},[h("span",{class:"brand-mark"},"Z"),h("span",[h("strong","Zubrika"),h("small","Учись в своём темпе")])]),
          h("nav",{"aria-label":"Основная навигация"},nav.map(navItem)),
          h("div",{class:"sidebar-foot"},[h("span",{class:"avatar"},(profile.value.display_name.trim().charAt(0)||"У").toUpperCase()),h("span",[h("strong",profile.value.display_name),h("small",profile.value.current_grade+" класс")])])
        ]),
        h("main",{class:["workspace",focused?"study-workspace":""]},[
          h("header",{class:"topbar"},[h("button",{type:"button",class:"mobile-brand",onClick:()=>go("home")},[h("span",{class:"brand-mark"},"Z"),h("strong","Zubrika")]),h("span",{class:"desktop-crumb"},"Учебное пространство"),canManage()?h("button",{type:"button",class:["mobile-admin-link",p==="admin"||p==="rbac"?"selected":""],"aria-label":"Открыть управление","aria-current":p==="admin"?"page":undefined,onClick:()=>go("admin")},[glyph("admin"),h("span","Управление")]):null,h("button",{type:"button",class:"profile-link",onClick:()=>go("profile"),"aria-label":"Открыть профиль"},[h("span",{class:"avatar"},(profile.value.display_name.trim().charAt(0)||"У").toUpperCase()),h("span",profile.value.display_name)])]),
          h("div",{class:["page-header",focused?"compact-study-title":""]},[focused?null:h("p",{class:"eyebrow"},"ZUBRIKA / "+(p==="home"?"ОБЗОР":"УЧЕБНОЕ ПРОСТРАНСТВО")),h("h1",{id:"page-title",tabindex:-1},pageLabels[p])]),
          ...alertPanel(),
          !focused&&(p==="training"||p==="exam")?sectionSwitch([{page:"training",label:"Тренировка"},{page:"exam",label:"Контрольная"}]):null,
          !focused&&(p==="decks"||p==="community")?sectionSwitch([{page:"decks",label:"Мои наборы"},{page:"community",label:"Сообщество"}]):null,
          (p==="admin"||p==="rbac")&&profile.value.is_admin?h("div",{class:"mobile-admin-switch"},[sectionSwitch([{page:"admin",label:"Управление"},{page:"rbac",label:"Роли и права"}])]):null,
          ["home","study","training","exam","progress"].includes(p)&&!focused?filterPanel():null,
          p==="home"?dashboard():p==="study"?studyPanel():p==="training"?h("div",[testPanel(),activeTest()?null:openPracticePanel()]):p==="exam"?testPanel():p==="progress"?h("div",[knowledgePanel(),statsPanel()]):p==="profile"?h("section",{class:"settings-card"},[profilePanel(),deletionPanel(),h("button",{type:"button",class:"secondary",onClick:()=>go("decks")},"Мои наборы"),h("button",{type:"button",class:"secondary",onClick:()=>go("community")},"Библиотека сообщества"),exclusionsPanel(),canManage()?h("button",{type:"button",class:"secondary",onClick:()=>go("admin")},"Кабинет управления"):null,profile.value.is_admin?h("button",{type:"button",class:"secondary",onClick:()=>go("rbac")},"Роли и права доступа"):null]):p==="rbac"?rbacPanel():p==="decks"?decksPanel():p==="community"?communityPanel():adminPanel()
        ]),
        h("nav",{class:"mobile-nav","aria-label":"Мобильная навигация"},[mobileItem("home","Главная",["home"]),mobileItem("study","Учить",["study"]),mobileItem("training","Тесты",["training","exam"],"exam"),mobileItem("decks","Наборы",["decks","community"]),mobileItem("progress","Прогресс",["progress"])])
      ]);
    };
  },
}).mount("#app");
