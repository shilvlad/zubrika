import { createApp, h, onMounted, ref, watch } from "vue";
import "./style.css";

interface Profile { email: string; display_name: string; current_grade: number; theme: "light" | "dark" | "system" }
interface Health { status: string; database: string; version: string; schema_revision: string }
interface Subject {code:string;name:string;description:string|null}
interface Topic {id:string;parent_id:string|null;code:string;name:string;description:string|null;directly_linked:boolean}
interface Catalog {curriculum:{code:string;version:string;name:string}|null;topics:Topic[]}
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
    throw new Error(message[response.status] ?? "Не удалось выполнить запрос.");
  }
  return response.json() as Promise<T>;
}

createApp({
  setup() {
    const enabled = ref(false), ready = ref(false), busy = ref(false);
    const health = ref<Health | null>(null), profile = ref<Profile | null>(null);
    const mode = ref<Mode>("login"), email = ref(""), password = ref(""), name = ref(""), grade = ref(7);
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
    watch(theme, value => document.documentElement.dataset.theme = value, {immediate: true});
    function setProfile(value: Profile) {
      profile.value = value;
      name.value = value.display_name; grade.value = value.current_grade; theme.value = value.theme;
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
      profile.value ? h("form",{onSubmit:(e:Event)=>{e.preventDefault();void act(async()=>{setProfile(await api<Profile>("/profile","PUT",{display_name:name.value,current_grade:grade.value,theme:theme.value}));message.value="Настройки сохранены.";});}},[
        h("h2","Личный кабинет"),h("p",profile.value.email),field("Псевдоним",name,{required:true,maxlength:60}),gradeField(),
        h("label",["Тема",h("select",{value:theme.value,onChange:(e:Event)=>theme.value=(e.target as HTMLSelectElement).value as Profile["theme"]},[h("option",{value:"system"},"Системная"),h("option",{value:"light"},"Светлая"),h("option",{value:"dark"},"Тёмная")])]),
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
      h("details",[h("summary","Технический статус"),h("section",[
        h("div",["Backend",h("strong",health.value?.status??"—")]),
        h("div",["PostgreSQL",h("strong",health.value?.database??"—")]),
        h("div",["Схема БД",h("code",health.value?.schema_revision??"—")]),
        h("div",["Версия",h("code",health.value?.version?.slice(0,12)??"—")])
      ]),button("Обновить статус",()=>{void refresh();})])
    ]);
  },
}).mount("#app");
