import { useEffect, useRef, useState } from "react";

import { type Task, TaskRequestError, fetchTaskData } from "./tasks";

interface Step {
  step_no: number;
  action_label: string;
}

export interface TaskProgress {
  task: Task;
  recorded_steps: number;
  latest_step: (Step & { status_label: string }) | null;
  pending_step: Step | null;
}

interface ProgressReading {
  snapshot: TaskProgress | null;
  issue: { message: string; recoverable: boolean } | null;
}

const UPDATE_INTERVAL_MS = 1_000;
const REPORT_GRACE_MS = 12_000;

export function useTaskProgress(runPath: string) {
  const [reading, setReading] = useState<ProgressReading>({ snapshot: null, issue: null });
  const refreshRef = useRef<((confirmed?: Task) => void) | null>(null);

  useEffect(() => {
    let timer: number | undefined;
    let request: AbortController | undefined;
    let failedReads = 0;
    let reportDeadline: number | undefined;

    function cancelRead() {
      window.clearTimeout(timer);
      request?.abort();
    }

    function showOffline() {
      cancelRead();
      setReading((previous) => ({
        ...previous,
        issue: { message: "浏览器当前处于离线状态。", recoverable: true },
      }));
    }

    function refresh(confirmed?: Task) {
      cancelRead();
      if (confirmed) {
        setReading((previous) => previous.snapshot
          ? {
              ...previous,
              snapshot: { ...previous.snapshot, task: confirmed,
                pending_step: confirmed.terminal ? null : previous.snapshot.pending_step },
            }
          : previous);
      }
      if (!navigator.onLine) {
        showOffline();
        return;
      }
      const current = new AbortController();
      request = current;
      const signal = AbortSignal.any([current.signal, AbortSignal.timeout(8_000)]);
      fetchTaskData<TaskProgress>(runPath + "/progress", { signal })
        .then((snapshot) => {
          if (current.signal.aborted) return;
          setReading({ snapshot, issue: null });
          failedReads = 0;
          const { task } = snapshot;
          if (!task.terminal) {
            timer = window.setTimeout(refresh, UPDATE_INTERVAL_MS);
          } else if (task.started_at && task.report_state === "pending") {
            // Terminal status may be committed just before the worker publishes the report.
            reportDeadline ??= Date.now() + REPORT_GRACE_MS;
            if (Date.now() < reportDeadline) timer = window.setTimeout(refresh, UPDATE_INTERVAL_MS);
          }
        })
        .catch((error: unknown) => {
          if (current.signal.aborted) return;
          const status = error instanceof TaskRequestError ? error.status : 0;
          const recoverable = status === 0 || status === 408 || status === 429 || status >= 500;
          const message = error instanceof TaskRequestError ? error.message : "暂时无法连接本机任务服务。";
          setReading((previous) => ({ ...previous, issue: { message, recoverable } }));
          if (recoverable && navigator.onLine) {
            failedReads += 1;
            timer = window.setTimeout(refresh, Math.min(failedReads * 2_000, 8_000));
          }
        });
    }

    const onOnline = () => refresh();
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) refresh();
    };
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", showOffline);
    window.addEventListener("pageshow", onPageShow);
    refreshRef.current = refresh;
    refresh();
    return () => {
      cancelRead();
      refreshRef.current = null;
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", showOffline);
      window.removeEventListener("pageshow", onPageShow);
    };
  }, [runPath]);

  return { ...reading, refresh: (confirmed?: Task) => refreshRef.current?.(confirmed) };
}
