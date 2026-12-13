import { useState } from "react";
import { api, eventCode } from "../api";
import { fmtTime } from "../hooks";
import MobileShell from "./MobileShell";

export default function MobileOffline() {
  const code = eventCode();
  const [file, setFile] = useState<File | null>(null);
  const [area, setArea] = useState("CONTESTANT");
  const [batch, setBatch] = useState<any>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("area", area);
      setBatch(await api.upload("/events/" + encodeURIComponent(code) + "/offline-batches", form));
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <MobileShell title="离线补录" subtitle={code} back="/m/">
      <div className="m-card">
        <p className="hint">
          断网签到时先在纸上勾选，恢复网络后上传勾选表。表头需包含：记录编号、勾选、原始到场时间。
          同一份文件重复上传不会新增任何人，会直接返回原批次。
        </p>
        <label className="hint">签到处</label>
        <select value={area} onChange={(event) => setArea(event.target.value)}>
          <option value="CONTESTANT">选手签到处</option>
          <option value="GUEST">嘉宾签到处</option>
          <option value="COMMON">综合签到处</option>
        </select>
        <input type="file" accept=".csv,text/csv" style={{ marginTop: 10 }} onChange={(event) => setFile(event.target.files?.[0] || null)} />
        <button className="primary" style={{ marginTop: 12, width: "100%" }} disabled={!file || busy} onClick={upload}>
          上传并核对
        </button>
      </div>
      {error && <div className="notice error">{error}</div>}
      {batch && (
        <div className="m-card">
          <h2>批次结果 {batch.replayed && <span className="tag brand">重复上传</span>}</h2>
          <div className="row">
            <span className="tag ok">新增 {batch.added}</span>
            <span className="tag warn">冲突 {batch.conflict}</span>
            <span className="tag">未找到 {batch.not_found}</span>
            <span className="tag">状态不符 {batch.status_mismatch}</span>
          </div>
          <p className="hint">操作人：{batch.operator_id} · 总行数 {batch.total_rows} · 当前到场 {batch.attendance_count}</p>
          {batch.conflict_rows?.map((row: any) => (
            <div className="notice warn" key={row.line_no} style={{ marginTop: 8 }}>
              第 {row.line_no} 行 {row.member_no}：先到 {fmtTime(row.detail?.first_checkin_at)} @ {row.detail?.first_area}
            </div>
          ))}
        </div>
      )}
    </MobileShell>
  );
}
