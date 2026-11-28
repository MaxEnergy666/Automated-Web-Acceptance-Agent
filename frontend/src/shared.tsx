import { Alert, Button, Spin } from "antd";

export const verdictLabels: Record<string, [string, string]> = {
  PASS: ["通过", "green"],
  FAIL: ["发现问题", "red"],
  INCONCLUSIVE: ["无法判断", "amber"],
  NOT_EVALUATED: ["未判定", "neutral"],
};

const dateFormat = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  timeZone: "Asia/Shanghai",
});

export function TaskTime({ value }: { value: string | null }) {
  if (!value) return <span>—</span>;
  // The task service stores UTC timestamps. Older responses omit the offset.
  const utc = /(?:Z|[+-][0-9]{2}:[0-9]{2})$/.test(value) ? value : `${value}Z`;
  return <time dateTime={utc}>{dateFormat.format(new Date(utc))}</time>;
}

export function Pill({ entry }: { entry: [string, string] }) {
  return <span className="pill" data-tone={entry[1]}>{entry[0]}</span>;
}

export function Verdict({ value, display }: { value: string; display?: string }) {
  const [label, tone] = verdictLabels[value] ?? verdictLabels.NOT_EVALUATED;
  return <Pill entry={[display ?? label, tone]} />;
}

export function Loading({ children }: { children: string }) {
  return <div className="loading" role="status"><Spin size="small" />{children}</div>;
}

export function ReadError({ title, message, refresh }: { title: string; message: string; refresh: () => void }) {
  return (
    <Alert type="error" showIcon title={title} description={message}
      action={<Button size="small" onClick={refresh}>重试</Button>} />
  );
}
