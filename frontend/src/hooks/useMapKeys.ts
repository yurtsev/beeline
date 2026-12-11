import { useCallback, useEffect, useState } from "react";
import { backend } from "../api/services";

interface MapKeyState {
  keys: string[];
  attempt: number;
  error: string | null;
}

export function isMapKeyError(error: { type: string; responseStatus?: number }): boolean {
  return (
    error.type === "invalidtilekey" ||
    (error.type === "rasterTileLoadError" && [401, 403, 429].includes(error.responseStatus ?? 0))
  );
}

export function useMapKeys() {
  const [state, setState] = useState<MapKeyState>({ keys: [], attempt: 0, error: null });

  useEffect(() => {
    let active = true;
    void backend.mapSettings().then(
      (settings) => {
        if (!active) return;
        const keys = [
          ...new Set(
            [...(settings.api_keys ?? []), settings.api_key]
              .map((key) => key.trim())
              .filter(Boolean),
          ),
        ];
        setState({
          keys,
          attempt: 0,
          error: keys.length ? null : "Добавьте map.api_keys в backend/config.toml",
        });
      },
      () => {
        if (active)
          setState({
            keys: [],
            attempt: 0,
            error: "Не удалось получить настройки карты. Проверьте подключение к серверу.",
          });
      },
    );
    return () => {
      active = false;
    };
  }, []);

  const { attempt } = state;
  const rejectKey = useCallback(() => {
    setState((current) => {
      // Несколько тайлов могут одновременно отклонить один и тот же ключ.
      // Позднее событие старой карты не должно пропустить следующий ключ.
      if (current.attempt !== attempt || !current.keys[attempt]) return current;
      const next = attempt + 1;
      return {
        ...current,
        attempt: next,
        error:
          next < current.keys.length
            ? null
            : "Все ключи карты отклонены или исчерпали лимит. Проверьте Map Tiles API и ограничения домена.",
      };
    });
  }, [attempt]);

  return {
    apiKey: state.keys[attempt] ?? null,
    attempt,
    error: state.error,
    rejectKey,
  };
}
