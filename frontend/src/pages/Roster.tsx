import { useState } from "react";
import { api, eventCode } from "../api";
import { useAsync } from "../hooks";

export default function Roster() {
  const code = eventCode();
  const [area, setArea] = useState("");
  const [error, setError] = useState("");
  const detail = useAsync(() => api.get("/events/" + encodeURIComponent(code)), [code]);
  const identities = useAsync(() => api.get("/events/" + encodeURIComponent(code) + "/stats/identities"), [code]);
  const roster = useAsync(
    () => api.get("/events/" + encodeURIComponent(code) + "/roster?format=json" + (area ? "&area=" + area : "")),
    [code, area]
  );

  const download = async () => {
    setError("");
    try {
      await api.download("/events/" + encodeURIComponent(code) + "/roster?area=" + area, "roster.csv");
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="card">
        <h2>身份构成（一人只计一次）</h2>
        <p className="hint">{identities.data?.note}</p>
        <div className="row">
          {(identities.data?.by_identity || []).map((bucket: any) => (
            <div className="card" key={bucket.identity} style={{ minWidth: 150 }}>
              <div className="stat">{bucket.count}</div>
              <div className="stat-label">{bucket.label}</div>
            </div>
          ))}
          {identities.data && identities.data.by_identity?.length === 0 && <p className="hint">暂无数据</p>}
        </div>
      </div>

      <div className="card">
        <h2>分流名单（导出字段不含手机号 / 邮箱）
          <span className="row">
            <select value={area} onChange={(event) => setArea(event.target.value)} style={{ width: 160 }}>
              <option value="">全部签到处</option>
              {(detail.data?.areas || []).map((item: any) => (
                <option key={item.id} value={item.code}>{item.name}</option>
              ))}
            </select>
            <button className="primary" onClick={download}>导出 CSV</button>
          </span>
        </h2>
        {error && <div className="notice error">{error}</div>}
        <table>
          <thead>
            <tr>{(roster.data?.columns || []).map((column: string) => <th key={column}>{column}</th>)}</tr>
          </thead>
          <tbody>
            {(roster.data?.rows || []).slice(0, 60).map((row: string[], index: number) => (
              <tr key={index}>{row.map((cell, cellIndex) => <td key={cellIndex}>{cell || "—"}</td>)}</tr>
            ))}
          </tbody>
        </table>
        <p className="hint">
          共 {roster.data?.row_count ?? 0} 行。导出前会调用 EVT-09 的 roster.export 权限桩；志愿者会收到 403 并记
          roster.export.denied 审计。工作人员（staff_excluded）不计入报名与到场统计。
        </p>
      </div>
    </div>
  );
}
