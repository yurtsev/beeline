import type { PlanStatus, RequestStatus, Skill, Transport } from "../api/types";

export const statusLabels: Record<RequestStatus, string> = {
  NOT_SENT: "Не назначена",
  SENT: "Отправлена",
  EN_ROUTE: "В пути",
  IN_PROGRESS: "В работе",
  COMPLETED: "Выполнена",
  OVERDUE: "Просрочена",
  CANCELLED: "Отменена",
};

export const planStatusLabels: Record<PlanStatus, string> = {
  // Wording of the user case: pending / approved / rejected; "Текущий" is a separate badge.
  draft: "Ожидает решения",
  approved: "Утверждён",
  superseded: "Утверждён ранее",
  rejected: "Отклонён",
};

export const skillLabels: Record<Skill, string> = {
  connection: "Подключение",
  emergency: "Авария",
  local: "Локальные работы",
};

export const transportLabels: Record<Transport, string> = {
  car: "Автомобиль",
  walking: "Пешком",
  bicycle: "Велосипед",
  transit: "Общественный транспорт",
};
