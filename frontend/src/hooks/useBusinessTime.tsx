import { createContext, useContext, type ReactNode } from "react";

const BusinessTimeContext = createContext<string | null>(null);

export function BusinessTimeProvider({
  simulationAt,
  children,
}: {
  simulationAt: string | null;
  children: ReactNode;
}) {
  return (
    <BusinessTimeContext.Provider value={simulationAt}>{children}</BusinessTimeContext.Provider>
  );
}

export function useBusinessTime(): string | null {
  return useContext(BusinessTimeContext);
}

export function businessNow(simulationAt?: string | null): { date: string; minutes: number } {
  if (simulationAt)
    return {
      date: simulationAt.slice(0, 10),
      minutes: Number(simulationAt.slice(11, 13)) * 60 + Number(simulationAt.slice(14, 16)),
    };
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/Moscow",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    })
      .formatToParts(new Date())
      .map((part) => [part.type, part.value]),
  );
  return {
    date: `${parts.year}-${parts.month}-${parts.day}`,
    minutes: Number(parts.hour) * 60 + Number(parts.minute),
  };
}
