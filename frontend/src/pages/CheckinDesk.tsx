import { useRef, useState } from "react";
import { api, eventCode } from "../api";
import { fmtTime, useAsync } from "../hooks";

const AREAS = [
  { code: "CONTESTANT", name: "选手签到处" },
  { code: "GUEST", name: "嘉宾签到处" },
  { code: "COMMON", name: "综合签到处" },
];

export default function CheckinDesk() {
  const code = eventCode();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<any>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [area, setArea] = useState("CONTESTANT");
  const [file, setFile] = useState<File | null>(null);
  const [batch, setBatch] = useState<any>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const detail = useAsync(() => api.get("/events/" + encodeURIComponent(code)), [code]);
  const recent = useAsync(() => api.get("/events/" + encodeURIComponent(code) + "/checkins?limit=30"), [code]);

  const lookup = async () => {
    setError("");
    setMessage("");
    try {
      const data = await api.get("/events/" + encodeURIComponent(code) + "/checkins/lookup?q=" + encodeURIComponent(query));
      setResult(data.items?.[0] || null);
      if (!data.items?.length) setError("名单中没有找到这个人，请核对姓名或编号");
    } catch (err: any) {
      setError(err.message);
    }
  };

  const checkin = async (item: any) => {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const payload = await api.post("/events/" + encodeURIComponent(code) + "/checkins", {
        member_no: item.member_no,
        area: item.area_code || area,
        device_id: "desk-" + area,
      });
      setMessage(payload.duplicate ? payload.message : "签到成功：" + payload.name + " @ " + payload.area?.name);
      setResult(null);
      recent.reload();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const exportRoster = async (target: string) => {
    try {
      await api.download("/events/" + encodeURIComponent(code) + "/roster?area=" + target, "roster-" + (target || "all") + ".csv");
    } catch (err: any) {
      setError(err.message + "（导出前会校验 roster.export 权限并写审计）");
    }
  };

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("area", area);
      const data = await api.upload("/events/" + encodeURIComponent(code) + "/offline-batches", form);
      setBatch(data);
      recent.reload();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const checkedIn = (recent.data?.items || []).filter((item: any) => item.source !== "offline");

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="card">
        <h2>签到台 · {code}
          <span className="row">
            <select value={area} onChange={(event) => setArea(event.target.value)} style={{ width: 150 }}>
              {AREAS.map((item) => <option key={item.code} value={item.code}>{item.name}</option>)}
            </select>
            <button onClick={() => exportRoster(area)}>导出本签到处名单</button>
          </span>
        </h2>
        <div className="row">
          <input
            className="grow"
            type="search"
            placeholder="姓名 / 参与编号 / 手机号后四位"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => event.key === "Enter" && lookup()}
          />
          <button className="primary" onClick={lookup}>查人</button>
        </div>
        {message && <div className="notice ok" style={{ marginTop: 12 }}>{message}</div>}
        {error && <div className="notice error" style={{ marginTop: 12 }}>{error}</div>}
        {result && (
          <div className="item" style={{ marginTop: 12 }}>
            <div>
              <strong>{result.name}</strong>
              <div className="meta">
                {result.member_no} · {result.identity_label} · {result.status_label} · 建议 {result.area || "任意签到处"}
                {result.checked_in && " · 已签到 " + result.checked_in_at + " @ " + result.checkin_area}
              </div>
            </div>
            <div className="actions">
              <button className="primary" disabled={busy} onClick={() => checkin(result)}>
                {result.checked_in ? "再次签到（应提示重复）" : "确认签到"}
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="desks">
        {AREAS.map((deskArea) => {
          const rows = checkedIn.filter((item: any) => item.area === deskArea.name);
          return (
            <section className="card" key={deskArea.code}>
              <h2>{deskArea.name}<span className="tag">{rows.length} 人</span></h2>
              <div className="list">
                {rows.slice(0, 10).map((row: any) => (
                  <div className="item" key={row.checkin_id}>
                    <div>
                      <strong>{row.name}</strong>
                      <div className="meta">{row.member_no} · {fmtTime(row.checked_in_at)}</div>
                    </div>
                    <span className="tag ok">已签到</span>
                  </div>
                ))}
                {rows.length === 0 && <p className="hint">暂无签到流水</p>}
              </div>
            </section>
          );
        })}
      </div>

      <div className="card">
        <h2>离线补录表（断网后补录）</h2>
        <p className="hint">
          表头：记录编号 / 勾选 / 原始到场时间。同一份文件重复上传会返回同一批次（replayed=true），不新增任何人；
          与在线签到冲突的行会单独列出，不会覆盖先到的那条。
        </p>
        <div className="row">
          <input ref={fileRef} type="file" accept=".csv,text/csv" onChange={(event) => setFile(event.target.files?.[0] || null)} />
          <button className="primary" disabled={!file || busy} onClick={upload}>上传补录</button>
        </div>
        {batch && (
          <div style={{ marginTop: 12 }}>
            <div className="row">
              <span className="tag ok">新增 {batch.added}</span>
              <span className="tag warn">冲突 {batch.conflict}</span>
              <span className="tag">未找到 {batch.not_found}</span>
              <span className="tag">状态不符 {batch.status_mismatch}</span>
              <span className="tag">未勾选 {batch.unchecked}</span>
              <span className="tag brand">重复上传？{batch.replayed ? "是（原批次）" : "否"}</span>
              <span className="tag">操作人 {batch.operator_id}</span>
            </div>
            {batch.conflict_rows?.length > 0 && (
              <table style={{ marginTop: 10 }}>
                <thead><tr><th>行号</th><th>编号</th><th>原始时间</th><th>冲突详情</th></tr></thead>
                <tbody>
                  {batch.conflict_rows.map((row: any) => (
                    <tr key={row.line_no}>
                      <td>{row.line_no}</td>
                      <td>{row.member_no}</td>
                      <td>{row.original_time}</td>
                      <td className="hint">先到：{fmtTime(row.detail?.first_checkin_at)} @ {row.detail?.first_area}（{row.detail?.first_source}）</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
