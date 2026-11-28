import { Button } from "antd";

import { Loading, ReadError, TaskTime, Verdict } from "./shared";
import { useRead } from "./tasks";

export const comparisonPage = "/?view=comparison";

const groupNames = { A: "固定脚本", B: "关闭检索", C: "开启检索" };
const groups = ["A", "B", "C"] as const;
type Group = typeof groups[number];

interface Fraction {
  n: number;
  d: number;
}

interface GroupMetrics {
  strict_completion: Fraction;
  normal_completion: Fraction;
  defect_detection: Fraction;
  false_release: Fraction;
  false_alarm: Fraction;
  valid_archive: Fraction;
  verdicts: Record<string, number>;
  elapsed_ms: { median: number; n: number } | null;
  reported_cost_peak_cny: string;
}

type Source = "protocol.json" | "summary.json" | "runs.csv";
const sourceNames: Record<Source, string> = {
  "protocol.json": "冻结协议", "summary.json": "原始汇总", "runs.csv": "下载逐次结果",
};

interface Comparison {
  status: string;
  planned_runs: number;
  settled_runs: number;
  distinct_cases: number;
  repeats: number;
  versions: {
    frozen_at_utc: string; base_commit: string; site: string; contract: string; checker: string;
    chromium: string; model: string; published_model_revision: string | null;
    snapshot: { id: string; index_version: string; document_count: number };
  };
  groups: Record<Group, GroupMetrics>;
  cases: { id: string; title: string; expected: string;
    groups: Record<Group, { complete: number; verdicts: string[] }> }[];
  paired: { wins: number; ties: number; losses: number };
  sources: Source[];
}

function Ratio({ value }: { value: Fraction }) {
  return <span className="numeric">{value.n} / {value.d}</span>;
}

function GroupHeading({ group }: { group: Group }) {
  return <th scope="col" aria-label={`${group} ${groupNames[group]}`}>
    {group}<span className="group-heading-name"> · {groupNames[group]}</span>
  </th>;
}

function Completion({ comparison }: { comparison: Comparison }) {
  const { distinct_cases, repeats, planned_runs, settled_runs } = comparison;
  return (
    <section className="panel" aria-labelledby="completion-heading">
      <div className="panel-header">
        <h2 id="completion-heading">P6 正式比较</h2>
        <p>{comparison.status} · {distinct_cases} 个场景 · 每种方式每场景 {repeats} 轮 · {settled_runs} / {planned_runs} 次已结束</p>
      </div>
      <div className="panel-body review-list">
        <div className="group-cards">
          {groups.map((group) => {
            const ratio = comparison.groups[group].strict_completion;
            return <article className="group-card" key={group} aria-label={`${group} ${groupNames[group]}`}>
              <h3>{group} · {groupNames[group]}</h3>
              <div className="score-line"><Ratio value={ratio} /><span className="muted">严格完成</span></div>
              <meter min={0} max={ratio.d} value={ratio.n} aria-label={`严格完成 ${ratio.n} / ${ratio.d}`} />
            </article>;
          })}
        </div>
        <p className="muted">严格完成要求必要操作、证据与预期结论齐备。按要求发现预设问题也计入。</p>
        <p>同场景同轮配对后，开启检索多完成 {comparison.paired.wins} 次，完成情况相同 {comparison.paired.ties} 次，少完成 {comparison.paired.losses} 次。</p>
      </div>
    </section>
  );
}

const metricRows = [
  ["正常场景正确完成", "normal_completion"], ["故障检出", "defect_detection"], ["误放行", "false_release"],
  ["正常误报", "false_alarm"], ["归档可复核", "valid_archive"],
] as const;

function Metrics({ comparison }: { comparison: Comparison }) {
  return (
    <section className="panel" aria-labelledby="metric-heading">
      <div className="panel-header"><h2 id="metric-heading">分项指标</h2></div>
      <div className="table-scroll" role="region" aria-label="分项指标表" tabIndex={0}>
        <table className="comparison-table metrics-table" aria-label="各组分项指标">
          <thead><tr><th scope="col">指标</th>
            {groups.map((group) => <GroupHeading key={group} group={group} />)}
          </tr></thead>
          <tbody>
            {metricRows.map(([label, key]) => <tr key={key}><th scope="row">{label}</th>
              {groups.map((group) => <td key={group}><Ratio value={comparison.groups[group][key]} /></td>)}
            </tr>)}
            <tr><th scope="row">无法判断</th>{groups.map((group) => {
              const stats = comparison.groups[group];
              return <td key={group}><Ratio value={{ n: stats.verdicts.INCONCLUSIVE ?? 0, d: stats.strict_completion.d }} /></td>;
            })}</tr>
            <tr><th scope="row">单次耗时中位数</th>{groups.map((group) => {
              const time = comparison.groups[group].elapsed_ms;
              return <td key={group}>{time ? `${(time.median / 1000).toFixed(2)} 秒` : "—"}</td>;
            })}</tr>
            <tr><th scope="row">模型请求估算费用（元）</th>{groups.map((group) => {
              const cost = comparison.groups[group].reported_cost_peak_cny;
              return <td key={group} className="numeric" title={cost}>{Number(cost).toFixed(4)}</td>;
            })}</tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}

function CaseMatrix({ cases }: { cases: Comparison["cases"] }) {
  return (
    <section className="panel" aria-labelledby="matrix-heading">
      <div className="panel-header"><h2 id="matrix-heading">逐场景结果</h2><p>每组按实际轮次排列</p></div>
      <div className="table-scroll" role="region" aria-label="逐场景结果表" tabIndex={0}>
        <table className="comparison-table case-matrix" aria-label="最终场景对照" role="table">
          <thead><tr><th scope="col">场景</th><th scope="col">预期</th>
            {groups.map((group) => <GroupHeading key={group} group={group} />)}
          </tr></thead>
          <tbody>{cases.map((item) => <tr key={item.id}>
            <th scope="row"><span className="run-id">{item.id}</span><span className="run-meta">{item.title}</span></th>
            <td><span className="matrix-label">预期</span><Verdict value={item.expected} /></td>
            {groups.map((group) => <td key={group}>
              <span className="matrix-label">{group} · {groupNames[group]}</span>
              <div className="rounds">{item.groups[group].verdicts.map((verdict, index) => (
                <Verdict key={index} value={verdict} />
              ))}</div>
            </td>)}
          </tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}

function ComparisonContext({ comparison }: { comparison: Comparison }) {
  const { versions, sources } = comparison;
  return (
    <section className="panel" aria-labelledby="context-heading">
      <div className="panel-header"><h2 id="context-heading">实验版本与适用范围</h2></div>
      <div className="panel-body review-list">
        <dl className="metadata">
          <dt>冻结时间</dt><dd><TaskTime value={versions.frozen_at_utc} />（北京时间）</dd>
          <dt>测试站点</dt><dd>{versions.site}</dd>
          <dt>用例与规则</dt><dd>{versions.contract} · {versions.checker}</dd>
          <dt>浏览器</dt><dd>Chromium {versions.chromium}</dd>
          <dt>模型</dt><dd>{versions.model} · {versions.published_model_revision ?? "发布版本未记录"}</dd>
          <dt>参考资料</dt><dd>{versions.snapshot.id} · {versions.snapshot.document_count} 份</dd>
          <dt>索引版本</dt><dd>{versions.snapshot.index_version}</dd>
          <dt>基线版本</dt><dd><span className="run-id" title={versions.base_commit}>{versions.base_commit.slice(0, 7)}</span></dd>
        </dl>
        <p>结论适用于这一个自建站、这次模型和最终集的两轮运行。其他网站、模型和长期稳定性需要独立验证。模型费用为当时价格下的估算，固定脚本的人工成本未计量。</p>
        <div className="run-actions">
          {sources.map((name) => <Button key={name} href={`/comparison/files/${name}`}>{sourceNames[name]}</Button>)}
        </div>
      </div>
    </section>
  );
}

export function ComparisonPage() {
  const { reading, refresh } = useRead<{ comparison: Comparison | null }>("/comparison");
  const comparison = reading.status === "ready" ? reading.data.comparison : null;
  return (
    <>
      <div className="page-heading header-with-action">
        <h1>结果比较</h1>
        {reading.status !== "error" && <Button onClick={refresh} loading={reading.status === "loading"}>重新读取</Button>}
      </div>
      {reading.status === "loading" && <div className="panel"><Loading>正在读取正式比较记录…</Loading></div>}
      {reading.status === "error" && <ReadError title="读取比较结果失败" message={reading.message} refresh={refresh} />}
      {reading.status === "ready" && !comparison && <div className="panel empty-state">
        <h2>暂无正式比较记录</h2><p>工作台从本机的 P6 归档读取正式比较。</p>
      </div>}
      {comparison && <div className="comparison-layout">
        <Completion comparison={comparison} />
        <Metrics comparison={comparison} />
        <ComparisonContext comparison={comparison} />
        <CaseMatrix cases={comparison.cases} />
      </div>}
    </>
  );
}
