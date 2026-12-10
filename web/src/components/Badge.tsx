import { OUTCOME_LABEL, STATUS_LABEL } from "../format";
import type { Outcome, RunStatus } from "../types";

export function StatusBadge({ status }: { status: RunStatus }) {
  return (
    <span className={`badge badge-${status}`} data-testid="run-status">
      {status === "running" && <span className="spinner" aria-hidden />}
      {STATUS_LABEL[status]}
    </span>
  );
}

export function OutcomeBadge({ outcome }: { outcome: Outcome }) {
  return <span className={`badge badge-${outcome}`}>{OUTCOME_LABEL[outcome]}</span>;
}
