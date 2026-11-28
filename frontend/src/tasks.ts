import { useEffect, useState } from "react";

export type Variant = "normal" | "fault";

export interface Catalog {
  site: { id: string; title: string };
  cases: { id: string; title: string }[];
}

export interface Task {
  run_id: string;
  rerun_of: string | null;
  case_id: string;
  case_title: string;
  case_version: string;
  dataset: string;
  site: string;
  checker_version: string;
  variant: Variant;
  state: string;
  terminal: boolean;
  verdict: string;
  summary: string | null;
  report_state: "pending" | "ready" | "failed";
  executor: "script" | "agent";
  model: string | null;
  rag: "off" | "baseline" | "on";
  rag_snapshot: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  links: { report: string };
}

export interface History {
  items: Task[];
  next_before: string | null;
}

export class TaskRequestError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
  }
}

export async function fetchTaskData<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, { cache: "no-store", ...options });
  if (!response.ok) {
    const body: { detail?: unknown } | null = await response.json().catch(() => null);
    const message = typeof body?.detail === "string" ? body.detail : `任务服务返回了错误（${response.status}）。`;
    throw new TaskRequestError(response.status, message);
  }
  return (await response.json()) as T;
}

type Reading<T> = { status: "loading" } | { status: "ready"; data: T } | { status: "error"; message: string };

export function useRead<T>(path: string) {
  const [reading, setReading] = useState<Reading<T>>({ status: "loading" });
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchTaskData<T>(path, { signal: controller.signal })
      .then((data) => setReading({ status: "ready", data }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          const message = error instanceof TaskRequestError ? error.message : "暂时无法连接本机任务服务。";
          setReading({ status: "error", message });
        }
      });
    return () => controller.abort();
  }, [path, revision]);

  function refresh() {
    setReading({ status: "loading" });
    setRevision((current) => current + 1);
  }

  return { reading, refresh };
}

export function taskPage(runId: string, before?: string | null, view?: "evidence") {
  const query = new URLSearchParams({ run: runId });
  if (before) query.set("before", before);
  if (view) query.set("view", view);
  return `/?${query}`;
}

export function taskPath(runId: string) {
  const lookup = /^[0-9a-f-]{36}$/.test(runId) ? runId : "invalid";
  return `/tasks/${lookup}`;
}

export function historyPage(before: string | null) {
  return before ? `/?${new URLSearchParams({ before })}` : "/";
}
