import type { ReactNode } from "react";
import {
  Bike,
  BusFront,
  CarFront,
  CircleUserRound,
  Footprints,
  Siren,
  Wrench,
  Zap,
} from "lucide-react";
import type { PlanStatus, RequestStatus, Skill, Transport } from "../api/types";
import { planStatusLabels, statusLabels } from "./labels";

export function StatusPill({ status }: { status: RequestStatus }) {
  return (
    <span className={`status-pill status-${status.toLowerCase()}`}>{statusLabels[status]}</span>
  );
}

export function PlanStatusPill({ status }: { status: PlanStatus }) {
  return <span className={`plan-pill plan-${status}`}>{planStatusLabels[status]}</span>;
}

export function TransportIcon({ transport, size = 15 }: { transport: Transport; size?: number }) {
  if (transport === "car") return <CarFront size={size} />;
  if (transport === "walking") return <Footprints size={size} />;
  if (transport === "bicycle") return <Bike size={size} />;
  return <BusFront size={size} />;
}

export function SkillIcon({ skill, size = 15 }: { skill: Skill; size?: number }) {
  if (skill === "emergency") return <Siren size={size} />;
  if (skill === "connection") return <Zap size={size} />;
  return <Wrench size={size} />;
}

export function Avatar({
  name,
  color = "#ffd400",
  small = false,
}: {
  name: string;
  color?: string;
  small?: boolean;
}) {
  const initials = name
    .split(" ")
    .slice(0, 2)
    .map((part) => part[0])
    .join("");
  return (
    <span className={`avatar ${small ? "avatar-small" : ""}`} style={{ backgroundColor: color }}>
      {initials || <CircleUserRound size={16} />}
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  text,
  action,
}: {
  icon: ReactNode;
  title: string;
  text: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <span className="empty-icon">{icon}</span>
      <h3>{title}</h3>
      <p>{text}</p>
      {action}
    </div>
  );
}
