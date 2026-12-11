import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { access, type AccountSession } from "../api/auth";
import { ApiError } from "../api/client";
import { AccessGate } from "./AccessGate";

vi.mock("../api/auth", () => ({
  access: {
    me: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    examples: vi.fn(),
    start: vi.fn(),
  },
}));

const account: AccountSession = {
  enabled: true,
  username: "test-user",
  workspace_id: "workspace-one",
  simulation_at: "2026-09-25T08:00:00",
  example_slug: "regular",
};

beforeEach(() => {
  vi.stubEnv("VITE_DEMO_MODE", "false");
  vi.mocked(access.examples).mockResolvedValue([
    {
      slug: "regular",
      title: "Обычный рабочий день",
      description: "Готовый пример",
      planning_date: "2026-09-25",
    },
  ]);
});

afterEach(() => {
  vi.resetAllMocks();
  vi.unstubAllEnvs();
});

describe("закрытый стенд", () => {
  it("не монтирует рабочий экран до успешного входа", async () => {
    vi.mocked(access.me).mockRejectedValueOnce(new ApiError(401, {})).mockResolvedValue(account);
    vi.mocked(access.login).mockResolvedValue({ ok: true });
    render(
      <AccessGate>
        <div>Рабочий экран</div>
      </AccessGate>,
    );
    await screen.findByRole("button", { name: "Войти" });
    expect(screen.queryByText("Рабочий экран")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Логин"), { target: { value: "test-user" } });
    fireEvent.change(screen.getByLabelText("Пароль"), { target: { value: "test-only-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Войти" }));
    await screen.findByText("Рабочий экран");
    expect(access.login).toHaveBeenCalledWith("test-user", "test-only-password");
  });

  it("открывает сохранённый пример и обновляет рабочее пространство", async () => {
    vi.mocked(access.me)
      .mockResolvedValueOnce(account)
      .mockResolvedValue({
        ...account,
        workspace_id: "workspace-two",
      });
    vi.mocked(access.start).mockResolvedValue({ workspace_id: "workspace-two" });
    render(
      <AccessGate>
        <div>Рабочий экран</div>
      </AccessGate>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Примеры и свои файлы" }));
    fireEvent.click(await screen.findByRole("button", { name: "Заново открыть пример" }));
    await waitFor(() => expect(access.start).toHaveBeenCalledWith("regular", undefined));
    await waitFor(() => expect(access.me).toHaveBeenCalledTimes(2));
  });

  it("создаёт чистую песочницу с датой пользовательских XLSX", async () => {
    vi.mocked(access.me).mockResolvedValue(account);
    vi.mocked(access.start).mockResolvedValue({ workspace_id: "new" });
    render(
      <AccessGate>
        <div>Рабочий экран</div>
      </AccessGate>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Примеры и свои файлы" }));
    fireEvent.change(screen.getByLabelText("Дата в ваших файлах"), {
      target: { value: "2026-08-03" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Начать со своих файлов" }));
    await waitFor(() => expect(access.start).toHaveBeenCalledWith(null, "2026-08-03"));
  });

  it("при выходе убирает пользовательские экраны", async () => {
    vi.mocked(access.me).mockResolvedValue(account);
    vi.mocked(access.logout).mockResolvedValue(undefined);
    render(
      <AccessGate>
        <div>Рабочий экран</div>
      </AccessGate>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Выйти" }));
    await screen.findByRole("button", { name: "Войти" });
    expect(screen.queryByText("Рабочий экран")).not.toBeInTheDocument();
  });
});
