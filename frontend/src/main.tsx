import { Alert, Button, ConfigProvider, Spin } from "antd";
import { type FormEvent, useRef, useState } from "react";
import { createRoot } from "react-dom/client";

import { type TaskProgress, useTaskProgress } from "./progress";
import {
  type Catalog, type History, type Task, type Variant,
  TaskRequestError, fetchTaskData, historyPage, taskPage, useRead,
} from "./tasks";
import "./styles.css";

const fontFamily = '"Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", system-ui, sans-serif';
const variantLabels: Record<Variant, string> = { normal: "正常版", fault: "预设故障版" };

const statusLabels: Record<string, [string, string]> = {
  queued: ["排队中", "neutral"],
  running: ["执行中", "blue"],
  verifying: ["核验中", "blue"],
  cancel_requested: ["正在取消", "amber"],
  cancelled: ["已取消", "neutral"],
  interrupted: ["已中断", "amber"],
  failed: ["执行失败", "red"],
  finished: ["已结束", "neutral"],
};

const verdictLabels: Record<string, [string, string]> = {
  PASS: ["通过", "green"],
  FAIL: ["发现问题", "red"],
  INCONCLUSIVE: ["无法判断", "amber"],
  NOT_EVALUATED: ["未判定", "neutral"],
};

const dateFormat = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  timeZone: "Asia/Shanghai",
});

function TaskTime({ value }: { value: string | null }) {
  if (!value) return <span>—</span>;
  // The task service stores UTC timestamps. Older responses omit the offset.
  const utc = /(?:Z|[+-][0-9]{2}:[0-9]{2})$/.test(value) ? value : `${value}Z`;
  return <time dateTime={utc}>{dateFormat.format(new Date(utc))}</time>;
}

function Pill({ entry }: { entry: [string, string] }) {
  return <span className="pill" data-tone={entry[1]}>{entry[0]}</span>;
}

function Loading({ children }: { children: string }) {
  return <div className="loading" role="status"><Spin size="small" />{children}</div>;
}

function ReadError({ title, message, refresh }: { title: string; message: string; refresh: () => void }) {
  return (
    <Alert type="error" showIcon title={title} description={message}
      action={<Button size="small" onClick={refresh}>重试</Button>} />
  );
}

function TaskForm({ catalog }: { catalog: Catalog }) {
  const submitting = useRef(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const values = new FormData(event.currentTarget);
    submitting.current = true;
    setBusy(true);
    setFailure(null);

    try {
      const task = await fetchTaskData<Task>("/tasks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_id: values.get("case_id"), variant: values.get("variant") }),
      });
      window.location.assign(taskPage(task.run_id));
    } catch (error) {
      if (error instanceof TaskRequestError && [403, 422].includes(error.status)) {
        setFailure(error.message);
      } else {
        setFailure("暂时无法确认是否提交成功。请先刷新运行历史，确认有无新任务。");
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return (
    <form className="panel-body task-form" onSubmit={submit} aria-label="提交任务">
      <div className="site-field">
        <span className="field-label">测试站点</span>
        <strong>{catalog.site.title}</strong>
        <span className="muted">{catalog.site.id} · 固定脚本</span>
      </div>
      <div className="form-control">
        <label className="field-label" htmlFor="case-id">验收用例</label>
        <select id="case-id" name="case_id" required disabled={busy}>
          {catalog.cases.map((item) => <option key={item.id} value={item.id}>{item.id} · {item.title}</option>)}
        </select>
      </div>
      <fieldset className="form-control" disabled={busy} aria-describedby="variant-help">
        <legend className="field-label">测试版本</legend>
        <div className="variant-options">
          <label><input type="radio" name="variant" value="normal" defaultChecked />{variantLabels.normal}</label>
          <label><input type="radio" name="variant" value="fault" />{variantLabels.fault}</label>
        </div>
        <p id="variant-help" className="field-help">预设故障版用于验证已知的业务异常。</p>
      </fieldset>
      {failure && <Alert type="error" showIcon title="提交遇到问题" description={failure} />}
      <Button type="primary" htmlType="submit" block loading={busy}>提交验收任务</Button>
    </form>
  );
}

function SubmitPanel() {
  const { reading, refresh } = useRead<Catalog>("/tasks/catalog");
  return (
    <section className="panel" aria-labelledby="submit-heading">
      <div className="panel-header"><h2 id="submit-heading">提交任务</h2></div>
      {reading.status === "loading" && <Loading>正在读取可用用例…</Loading>}
      {reading.status === "error" && <div className="panel-body">
        <ReadError title="读取可用用例失败" message={reading.message} refresh={refresh} />
      </div>}
      {reading.status === "ready" && (reading.data.cases.length > 0
        ? <TaskForm catalog={reading.data} />
        : <p className="panel-body muted">当前没有可提交的用例。</p>)}
    </section>
  );
}

function HistoryTable({ history, before }: { history: History; before: string | null }) {
  return (
    <>
      <table className="history-table" aria-label="历史任务" role="table">
        <thead>
          <tr><th scope="col">用例</th><th scope="col">执行状态</th><th scope="col">验收结论</th><th scope="col">提交时间</th></tr>
        </thead>
        <tbody>
          {history.items.map((task) => (
            <tr key={task.run_id}>
              <td>
                <a className="task-link" href={taskPage(task.run_id, before)}>{task.case_title}</a>
                <span className="run-meta">{task.case_id} · {variantLabels[task.variant]}</span>
              </td>
              <td><Pill entry={statusLabels[task.state] ?? ["未知状态", "neutral"]} /></td>
              <td><Pill entry={verdictLabels[task.verdict] ?? verdictLabels.NOT_EVALUATED} /></td>
              <td className="history-time">
                <TaskTime value={task.created_at} />
                <span className="run-meta run-id" title={task.run_id}>{task.run_id.slice(0, 8)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {(before || history.next_before) && <nav className="pager" aria-label="运行历史翻页">
        {before && <Button href={historyPage(null)}>回到最新</Button>}
        {history.next_before && <Button href={historyPage(history.next_before)}>更早记录 →</Button>}
      </nav>}
    </>
  );
}

function HistoryPanel({ before }: { before: string | null }) {
  const query = new URLSearchParams({ limit: "10" });
  if (before) query.set("before", before);
  const { reading, refresh } = useRead<History>(`/tasks?${query}`);

  return (
    <section className="panel" aria-labelledby="history-heading" aria-busy={reading.status === "loading"}>
      <div className="panel-header header-with-action">
        <div><h2 id="history-heading">运行历史</h2><p>按提交时间从新到旧 · 北京时间</p></div>
        {reading.status !== "error" && <Button onClick={refresh} loading={reading.status === "loading"}>刷新历史</Button>}
      </div>
      {reading.status === "loading" && <Loading>正在读取运行历史…</Loading>}
      {reading.status === "error" && <div className="panel-body">
        <ReadError title="读取历史失败" message={reading.message} refresh={refresh} />
        {before && <a className="back-link" href={historyPage(null)}>回到最新</a>}
      </div>}
      {reading.status === "ready" && (reading.data.items.length > 0
        ? <HistoryTable history={reading.data} before={before} />
        : <div className="empty-state">
          <h3>{before ? "没有更早的记录" : "还没有运行记录"}</h3>
          {before ? <a href={historyPage(null)}>回到最新</a> : <p>提交任务后，这里会显示每次运行的状态和结论。</p>}
        </div>)}
    </section>
  );
}

function RunPanels({ progress, stale }: { progress: TaskProgress; stale: boolean }) {
  const { task, recorded_steps, latest_step, pending_step } = progress;
  return (
    <div className="detail-grid">
      <section className="panel" aria-labelledby="result-heading">
        <div className="panel-header"><h2 id="result-heading">执行与验收</h2></div>
        <div className="panel-body result-body" aria-live="polite">
          <dl className="outcome">
            <div><dt>执行状态</dt><dd><Pill entry={statusLabels[task.state] ?? ["未知状态", "neutral"]} /></dd></div>
            <div><dt>验收结论</dt><dd><Pill entry={verdictLabels[task.verdict] ?? verdictLabels.NOT_EVALUATED} /></dd></div>
          </dl>
          <div className="progress-summary">
            <div className="progress-heading">
              <strong>已记录 {recorded_steps} 步</strong>
              {!task.terminal && !stale && <span className="muted">自动更新</span>}
            </div>
            {pending_step && <p>第 {pending_step.step_no} 步 · {pending_step.action_label} · 等待记录</p>}
            {latest_step && <p className="muted">
              最近记录 · 第 {latest_step.step_no} 步 · {latest_step.action_label} · {latest_step.status_label}
            </p>}
          </div>
          {task.state === "cancel_requested" && <p className="muted">已申请取消，等待任务服务确认停止。</p>}
          {!task.terminal && task.state !== "queued" && <p className="muted">取消后，已经发生的网站改动会保留。</p>}
          <p className="summary">{task.summary ?? "任务服务尚未记录验收结论。"}</p>
          {task.report_state === "ready"
            ? <Button type="primary" href={task.links.report}>查看原始报告</Button>
            : <p className="muted">{task.report_state === "failed" ? "报告生成失败" : "暂无报告"}</p>}
        </div>
      </section>
      <section className="panel" aria-labelledby="metadata-heading">
        <div className="panel-header"><h2 id="metadata-heading">任务信息</h2><p>时间为北京时间</p></div>
        <dl className="panel-body metadata">
          <dt>用例</dt><dd>{task.case_id} · {task.case_version}</dd>
          <dt>测试版本</dt><dd>{variantLabels[task.variant]}</dd>
          <dt>执行方式</dt><dd>{task.executor === "script" ? "固定脚本" : "智能体"}</dd>
          {task.model && <><dt>模型</dt><dd>{task.model}</dd></>}
          {task.rag !== "off" && <><dt>资料检索</dt><dd>{task.rag_snapshot ?? "关闭检索的对照运行"}</dd></>}
          <dt>站点与数据</dt><dd>{task.site} · {task.dataset}</dd>
          <dt>验收规则</dt><dd>{task.checker_version}</dd>
          <dt>提交时间</dt><dd><TaskTime value={task.created_at} /></dd>
          <dt>开始执行</dt><dd><TaskTime value={task.started_at} /></dd>
          <dt>结束时间</dt><dd><TaskTime value={task.finished_at} /></dd>
          {task.rerun_of && <><dt>原任务</dt><dd><a className="run-id" href={taskPage(task.rerun_of)}>{task.rerun_of}</a></dd></>}
        </dl>
      </section>
    </div>
  );
}

type RunAction = "cancel" | "rerun";
type ActionNotice = {
  type: "info" | "warning" | "error";
  message: string;
  checkHistory?: boolean;
  awaitingCancellation?: boolean;
};

function RunDetail({ runId, before }: { runId: string; before: string | null }) {
  const lookupId = /^[0-9a-f-]{36}$/.test(runId) ? runId : "invalid";
  const runPath = `/tasks/${lookupId}`;
  const { snapshot, issue, refresh } = useTaskProgress(runPath);
  const task = snapshot?.task;
  const action: RunAction | null = task?.terminal ? "rerun"
    : task && ["queued", "running", "verifying"].includes(task.state) ? "cancel" : null;
  const actionLock = useRef(false);
  const [pending, setPending] = useState<RunAction | null>(null);
  const [notice, setNotice] = useState<ActionNotice | null>(null);
  const visibleNotice = notice?.awaitingCancellation && (task?.terminal || task?.state === "cancel_requested")
    ? null : notice;

  async function act(requested: RunAction) {
    if (actionLock.current || issue || requested !== action) return;
    actionLock.current = true;
    setPending(requested);
    setNotice(null);
    try {
      const options = { method: "POST", signal: AbortSignal.timeout(10_000) };
      if (requested === "cancel") {
        const updated = await fetchTaskData<Task & { cancellation: string }>(runPath + "/cancel", options);
        refresh(updated);
        if (updated.cancellation === "already_ended") {
          setNotice({ type: "info", message: "任务已经结束，页面保留该次验收结果。" });
        }
      } else {
        const rerun = await fetchTaskData<Task>(runPath + "/rerun", options);
        window.location.assign(taskPage(rerun.run_id, before));
      }
    } catch (error) {
      if (error instanceof TaskRequestError && [403, 404, 409, 422].includes(error.status)) {
        setNotice({ type: "error", message: error.message });
      } else if (requested === "rerun") {
        setNotice({ type: "warning", message: "暂时无法确认是否创建了新任务。请先到运行历史核对。",
          checkHistory: true });
      } else {
        setNotice({ type: "warning", message: "暂时无法确认取消结果，会继续读取该任务。",
          awaitingCancellation: true });
      }
      refresh();
    } finally {
      actionLock.current = false;
      setPending(null);
    }
  }

  return (
    <>
      <a className="back-link" href={historyPage(before)}>← 返回运行历史</a>
      <div className="page-heading header-with-action">
        <div>
          <h1>{task?.case_title ?? "任务详情"}</h1>
          <p>任务编号 <span className="run-id">{runId}</span></p>
        </div>
        <div className="run-actions">
          {!issue && <Button onClick={() => refresh()} loading={!snapshot}>刷新状态</Button>}
          {action === "cancel" && <Button danger onClick={() => void act("cancel")}
            disabled={!!issue || pending !== null} loading={pending === "cancel"}>取消任务</Button>}
          {action === "rerun" && <Button onClick={() => void act("rerun")}
            disabled={!!issue || pending !== null} loading={pending === "rerun"}>按原设置重跑</Button>}
        </div>
      </div>
      {(issue || visibleNotice) && <div className="run-alerts">
        {issue?.recoverable && <Alert type="warning" showIcon
          title={snapshot ? "连接暂时中断，保留上次记录" : "正在恢复连接"}
          description={`${issue.message}恢复连接后会自动更新。`}
          action={<Button size="small" onClick={() => refresh()}>重试</Button>} />}
        {issue && !issue.recoverable && <ReadError title="读取任务详情失败"
          message={issue.message} refresh={() => refresh()} />}
        {visibleNotice && <Alert type={visibleNotice.type} showIcon title={visibleNotice.message}
          description={visibleNotice.checkHistory && <a href={historyPage(null)}>查看最新历史</a>} />}
      </div>}
      {!snapshot && !issue && <div className="panel"><Loading>正在读取任务详情…</Loading></div>}
      {snapshot && <RunPanels progress={snapshot} stale={!!issue} />}
    </>
  );
}

function App() {
  const query = new URLSearchParams(window.location.search);
  const runId = query.get("run");
  const before = query.get("before");

  return (
    <ConfigProvider
      button={{ autoInsertSpace: false }}
      theme={{ token: { fontFamily, colorPrimary: "#224ec1", colorText: "#172642", borderRadius: 7, controlHeight: 38 } }}
    >
      <a className="skip-link" href="#main">跳到主要内容</a>
      <header className="app-header">
        <div className="shell topbar">
          <a className="brand" href="/"><span className="brand-mark" aria-hidden="true" />网站自动验收</a>
        </div>
      </header>
      <main className="shell main" id="main">
        {runId ? <RunDetail runId={runId} before={before} /> : <>
          <div className="page-heading"><h1>验收工作台</h1></div>
          <div className="dashboard"><SubmitPanel /><HistoryPanel before={before} /></div>
        </>}
      </main>
    </ConfigProvider>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
