import { createApp, h, onMounted, ref } from "vue";
import "./style.css";

interface Health {
  status: string;
  database: string;
  environment: string;
  version: string;
  schema_revision: string | null;
}
createApp({
  setup() {
    const status = ref<Health | null>(null);
    const error = ref("");
    const loading = ref(false);
    async function refresh() {
      loading.value = true;
      error.value = "";
      try {
        const response = await fetch("/api/v1/health", { cache: "no-store", signal: AbortSignal.timeout(8000) });
        status.value = await response.json() as Health;
        if (!response.ok) error.value = "Backend сообщил об ошибке.";
      } catch {
        status.value = null;
        error.value = "API недоступен.";
      } finally {
        loading.value = false;
      }
    }
    onMounted(refresh);
    return () => h("main", [
      h("p", { class: "eyebrow" }, "ТЕХНИЧЕСКОЕ ОКРУЖЕНИЕ · DEV"),
      h("h1", "Zubrika"),
      h("p", "Базовая инфраструктура и миграции образовательной платформы."),
      h("section", { "aria-live": "polite" }, [
        h("div", ["Frontend", h("strong", { class: "ok" }, "OK")]),
        h("div", ["Backend", h("strong", { class: status.value?.status === "ok" ? "ok" : "pending" }, status.value?.status ?? "—")]),
        h("div", ["PostgreSQL", h("strong", { class: status.value?.database === "ok" ? "ok" : "pending" }, status.value?.database ?? "—")]),
        h("div", ["Схема БД", h("code", status.value?.schema_revision ?? "—")]),
        h("div", ["Версия", h("code", { title: status.value?.version }, status.value?.version?.slice(0, 12) ?? "—")]),
      ]),
      h("p", { role: "status" }, loading.value ? "Проверка…" : error.value || "Техническая заглушка. Регистрация пока отключена."),
      h("button", { disabled: loading.value, onClick: refresh }, "Обновить статус"),
    ]);
  },
}).mount("#app");
