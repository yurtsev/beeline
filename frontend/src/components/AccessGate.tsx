import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ApiError } from "../api/client";
import { access, type AccountSession, type SandboxExample } from "../api/auth";
import { BeelineLogo } from "./BeelineLogo";
import { clearRoadRouteCache } from "../api/dgisRouting";
import { BusinessTimeProvider } from "../hooks/useBusinessTime";

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Не удалось выполнить действие";
}

export function AccessGate({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<AccountSession | null>(null);
  const [checking, setChecking] = useState(true);
  const [error, setError] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const forcedDemo = import.meta.env.VITE_DEMO_MODE === "true";

  useEffect(() => {
    if (forcedDemo) return;
    let active = true;
    void access
      .me()
      .then(
        (value) => {
          if (active) setAccount(value);
        },
        (reason: unknown) => {
          if (active && !(reason instanceof ApiError && reason.status === 401)) {
            setError(message(reason));
          }
        },
      )
      .finally(() => {
        if (active) setChecking(false);
      });
    const expired = () => {
      clearRoadRouteCache();
      setAccount(null);
      setError("Сессия истекла. Войдите снова.");
    };
    window.addEventListener("planner:unauthorized", expired);
    return () => {
      active = false;
      window.removeEventListener("planner:unauthorized", expired);
    };
  }, [forcedDemo]);

  async function login(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await access.login(username, password);
      clearRoadRouteCache();
      setPassword("");
      setAccount(await access.me());
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  if (forcedDemo) return children;
  if (checking)
    return (
      <main className="access-screen" aria-busy="true">
        Проверяем доступ…
      </main>
    );
  if (!account)
    return (
      <main className="access-screen">
        <form className="access-card" onSubmit={(event) => void login(event)}>
          <BeelineLogo />
          <p className="access-eyebrow">Закрытый демонстрационный стенд</p>
          <h1>Планирование выездов</h1>
          <p>Войдите в личную песочницу. Ваши изменения не затронут других участников.</p>
          <label>
            Логин
            <input
              autoComplete="username"
              required
              maxLength={80}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
          </label>
          <label>
            Пароль
            <input
              type="password"
              autoComplete="current-password"
              required
              maxLength={256}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error ? (
            <p role="alert" className="access-error">
              {error}
            </p>
          ) : null}
          <button className="access-primary" type="submit" disabled={busy}>
            {busy ? "Входим…" : "Войти"}
          </button>
        </form>
      </main>
    );
  if (!account.enabled) return children;
  return (
    <BusinessTimeProvider simulationAt={account.simulation_at}>
      <div key={account.workspace_id}>
        <SandboxBar account={account} onAccount={setAccount} onLogout={() => setAccount(null)} />
        {children}
      </div>
    </BusinessTimeProvider>
  );
}

function SandboxBar({
  account,
  onAccount,
  onLogout,
}: {
  account: AccountSession;
  onAccount: (account: AccountSession) => void;
  onLogout: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [examples, setExamples] = useState<SandboxExample[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [date, setDate] = useState(account.simulation_at?.slice(0, 10) ?? "");
  const [tips, setTips] = useState(false);

  useEffect(() => {
    let active = true;
    void access.examples().then(
      (value) => {
        if (active) setExamples(value);
      },
      (reason: unknown) => {
        if (active) setError(message(reason));
      },
    );
    return () => {
      active = false;
    };
  }, []);

  async function start(slug: string | null) {
    setBusy(true);
    setError("");
    try {
      await access.start(slug, slug ? undefined : date || undefined);
      clearRoadRouteCache();
      onAccount(await access.me());
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    setBusy(true);
    try {
      await access.logout();
      clearRoadRouteCache();
      onLogout();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="sandbox-bar" aria-label="Личная песочница">
      <div className="sandbox-toolbar">
        <strong>Личная песочница · {account.username}</strong>
        {account.simulation_at ? (
          <span>Время сценария: {account.simulation_at.replace("T", " ")}</span>
        ) : null}
        <button onClick={() => setOpen(!open)} aria-expanded={open}>
          Примеры и свои файлы
        </button>
        {account.example_slug ? (
          <button disabled={busy} onClick={() => setOpen(true)}>
            Начать заново
          </button>
        ) : null}
        <button onClick={() => setTips(!tips)} aria-expanded={tips}>
          Как попробовать
        </button>
        <button disabled={busy} onClick={() => void logout()}>
          Выйти
        </button>
      </div>
      {tips ? (
        <p className="sandbox-tips">
          Выберите пример → изучите карту и назначения → добавьте событие в «Планировании» →
          сравните версии → утвердите план и скачайте отчёт.
        </p>
      ) : null}
      {open ? (
        <div className="sandbox-picker">
          <h2>С чего начнём?</h2>
          <p>
            Будет создана новая личная песочница. Текущие изменения останутся в прежней, но в
            интерфейсе откроется новая. Другие пользователи ничего не потеряют.
          </p>
          <div className="sandbox-examples">
            {examples.map((example) => (
              <article key={example.slug}>
                <h3>{example.title}</h3>
                <p>{example.description}</p>
                <small>Готовый расчёт · без повторных вызовов API</small>
                <button disabled={busy} onClick={() => void start(example.slug)}>
                  {account.example_slug === example.slug
                    ? "Заново открыть пример"
                    : "Открыть пример"}
                </button>
                <a href={`/api/sandbox/examples/${encodeURIComponent(example.slug)}/files`}>
                  Скачать исходные XLSX
                </a>
              </article>
            ))}
            <article>
              <h3>Свои файлы</h3>
              <p>
                Создайте чистую песочницу, затем загрузите пару XLSX в разделе «Планирование». Новые
                адреса и маршруты могут потребовать API.
              </p>
              <label>
                Дата в ваших файлах
                <input type="date" value={date} onChange={(event) => setDate(event.target.value)} />
              </label>
              <button disabled={busy} onClick={() => void start(null)}>
                Начать со своих файлов
              </button>
            </article>
          </div>
          {!examples.length ? (
            <p>Примеры ещё не подготовлены администратором. Загрузка своих файлов доступна.</p>
          ) : null}
          <button onClick={() => setOpen(false)}>Закрыть</button>
        </div>
      ) : null}
      {error ? (
        <p className="access-error" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  );
}
