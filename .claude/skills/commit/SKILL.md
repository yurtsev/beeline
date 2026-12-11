---
name: commit
description: Commit staged/unstaged changes as one or more well-scoped git commits — Conventional Commits in Russian, no Claude self-attribution, split unrelated changes instead of one giant commit. Use whenever the user asks to commit changes.
---

# commit

Коммитит текущие изменения по правилам [GIT.md](../../docs/GIT.md):
формат сообщения, деление на коммиты, атрибуция. Запускается, когда
пользователь попросил закоммитить.

## Шаги

1. **Собери картину.** В корне репозитория: `git status --short` и
   `git diff` (staged и unstaged). Прочитай `git log --oneline -15`, чтобы
   попасть в стиль формулировок. Отдельно проверь, не затронуты ли
   `frontend/package-lock.json`, `backend/uv.lock`, миграции и конфиги — их
   изменения должны быть осознанной частью группы.

2. **Раздели на логические группы.** Группа — одно изменение, которое
   ревьюер прочитал бы целиком. Несвязанные изменения в одном файле делятся
   хантами (`git add -p`). Изменения, которые явно не относятся к задаче
   пользователя, покажи ему и спроси, коммитить ли их.

3. **Закоммить каждую группу.** `git add` с конкретными файлами или
   хантами, затем `git commit` с сообщением по формату GIT.md. Тело — когда
   нужно объяснить «почему».

4. **Покажи итог.** `git log --oneline` на число созданных коммитов и
   коротко, как разбиты изменения.

Push и merge — по отдельной команде пользователя.

## Формат

```
<type>(<scope>): <что сделано>
```

- `type`: `feat`/`fix`/`refactor`/`perf`/`test`/`docs`/`style`/`build`/`ci`/`chore`.
- `scope`: `backend`, `frontend`, `api`, `db`, `planning`, `plans`,
  `reports`, `config`, `infra`; опускается, если изменение сквозное.
- Описание — прошедшее время, мужской род: «добавил», «перевёл»,
  «исправил».
- Без точки в конце, без `wip`, `правки`, `ещё немного`.

Никогда не указывай себя — ни автором, ни соавтором, ни в каком виде.
Никаких `Co-Authored-By`, `Generated with Claude Code`, упоминаний модели
или Anthropic.
