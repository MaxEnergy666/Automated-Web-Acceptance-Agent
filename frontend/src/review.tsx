import { Button } from "antd";

import { Loading, ReadError, Verdict } from "./shared";
import { taskPage, taskPath, useRead } from "./tasks";

interface EvidenceFile {
  name: string;
  label: string;
  error: string | null;
  href: string | null;
}

interface Check {
  number: number;
  label: string;
  outcome: string;
  display: string;
  expected: string;
  actual: string;
  reason: string | null;
  differences: string[];
  references: { name: string; step: number | null }[];
}

interface Retrieval {
  snapshot: string | null;
  calls: {
    query: string; status: string;
    citations: { citation: string; heading: string; text: string; source: string }[];
  }[];
}

interface Review {
  title: string;
  state: string;
  display: string;
  outcome: string;
  summary: string | null;
  reason: string | null;
  evidence_invalid: boolean;
  remaining: number;
  checks: Check[];
  files: Record<string, EvidenceFile>;
  retrieval: Retrieval | null;
  report: string | null;
}

function CheckList({ review }: { review: Review }) {
  return (
    <section className="panel" aria-labelledby="checks-heading">
      <div className="panel-header"><h2 id="checks-heading">逐项对照</h2></div>
      <div className="panel-body review-list">
        {review.checks.length === 0 && <p className="muted">此任务暂无已记录的逐项结论。</p>}
        {review.checks.map((check) => (
          <details className="check-card" key={check.number} open={["FAIL", "INCONCLUSIVE"].includes(check.outcome)}>
            <summary><strong>{check.label}</strong><Verdict value={check.outcome} display={check.display} /></summary>
            <div className="check-content">
              {check.reason && <p className="muted">原因 · {check.reason}</p>}
              {check.differences.map((difference) => <p key={difference}>{difference}</p>)}
              <div className="value-grid">
                <div><h3>预期</h3><pre>{check.expected}</pre></div>
                <div><h3>实际</h3><pre>{check.actual}</pre></div>
              </div>
              {check.references.length > 0 && <ul className="reference-list" aria-label="该项证据">
                {check.references.map((ref) => {
                  const file = review.files[ref.name];
                  const name = ref.step ? `步骤 ${ref.step} · ${file.label}` : file.label;
                  const href = ref.step && review.report ? `${review.report}#step-${ref.step}` : file.href;
                  return <li key={`${ref.name}:${ref.step}`}>
                    {file.href && href ? <a href={href}>{name}</a> : <span>{name}（失效）</span>}
                  </li>;
                })}
              </ul>}
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}

function EvidenceFiles({ files }: { files: Review["files"] }) {
  const entries = Object.values(files);
  const screenshot = files["page.png"]?.href;
  return (
    <section className="panel" aria-labelledby="files-heading">
      <div className="panel-header"><h2 id="files-heading">证据文件</h2></div>
      <div className="panel-body review-list">
        {entries.length === 0 ? <p className="muted">此任务暂无已归档的证据。</p> :
          <ul className="evidence-files">
            {entries.map((file) => <li key={file.name}>
              {file.href ? <a href={file.href}>{file.label}</a> : <strong>{file.label} · 失效</strong>}
              {file.error && <small>{file.error}</small>}
            </li>)}
          </ul>}
        {screenshot && <a href={screenshot} className="evidence-image">
          <img src={screenshot} alt="练习站的原始页面截图" loading="lazy" />
        </a>}
      </div>
    </section>
  );
}

function References({ retrieval }: { retrieval: Retrieval }) {
  return (
    <section className="panel review-references" aria-labelledby="citations-heading">
      <div className="panel-header">
        <h2 id="citations-heading">查询与引用</h2>
        {retrieval.snapshot && <p className="run-id">{retrieval.snapshot}</p>}
      </div>
      <div className="panel-body review-list">
        {retrieval.calls.length === 0 && <p className="muted">此任务未发起资料查询。</p>}
        {retrieval.calls.map((call, index) => (
          <details className="check-card" key={index} open={call.citations.length > 0}>
            <summary><strong>{call.query}</strong><span className="muted">{call.status}</span></summary>
            <div className="check-content">
              {call.citations.length === 0 && <p className="muted">本次查询无实际引用。</p>}
              {call.citations.map((item) => <div className="citation" key={item.citation}>
                <h3>{item.heading}</h3>
                <blockquote>{item.text}</blockquote>
                <small>{item.source} · {item.citation}</small>
              </div>)}
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}

export function EvidencePage({ runId, before }: { runId: string; before: string | null }) {
  const { reading, refresh } = useRead<Review>(taskPath(runId) + "/review");
  const review = reading.status === "ready" ? reading.data : null;
  return (
    <>
      <a className="back-link" href={taskPage(runId, before)}>← 返回任务详情</a>
      <div className="page-heading header-with-action">
        <div><h1>验收证据</h1><p>{review?.title} <span className="run-id">{runId}</span></p></div>
        {reading.status !== "error" && <Button onClick={refresh} loading={reading.status === "loading"}>重新核对</Button>}
      </div>
      {reading.status === "loading" && <div className="panel"><Loading>正在核对证据…</Loading></div>}
      {reading.status === "error" &&
        <ReadError title="读取验收证据失败" message={reading.message} refresh={refresh} />}
      {review && <div className="review-layout">
        <section className="panel review-overall" aria-labelledby="review-heading">
          <div className="panel-body">
            <div className="review-decision">
              <h2 id="review-heading">整单结论</h2>
              <Verdict value={review.outcome} display={review.display} />
              {review.state !== review.display && <span className="muted">执行状态 · {review.state}</span>}
            </div>
            {review.summary && <p>{review.summary}</p>}
            {review.reason && review.reason !== review.display && !review.evidence_invalid &&
              <p className="muted">原因 · {review.reason}</p>}
            {review.remaining > 0 && <p className="muted">还有 {review.remaining} 项检查未完成。</p>}
            {review.report && <a href={review.report}>查看原始报告</a>}
          </div>
        </section>
        <CheckList review={review} />
        <EvidenceFiles files={review.files} />
        {review.retrieval && <References retrieval={review.retrieval} />}
      </div>}
    </>
  );
}
