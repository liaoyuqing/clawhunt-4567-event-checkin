import { useState } from "react";
import { api, eventCode } from "../api";
import { useAsync } from "../hooks";

export default function Review() {
  const code = eventCode();
  const [status, setStatus] = useState("pending");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const { data, error, reload } = useAsync(
    () => api.get("/events/" + encodeURIComponent(code) + "/participations?status=" + status + "&query=" + encodeURIComponent(query)),
    [code, status, query]
  );
  const duplicates = useAsync(() => api.get("/events/" + encodeURIComponent(code) + "/duplicates"), [code]);

  const decide = async (item: any, decision: "approve" | "reject") => {
    setBusy(item.id);
    setMessage("");
    try {
      await api.post("/events/" + encodeURIComponent(code) + "/participations/" + item.member_no + "/review", {
        decision,
        note: decision === "approve" ? "现场审核通过" : "资料不符合要求",
      });
      setMessage("已" + (decision === "approve" ? "通过" : "拒绝") + "：" + item.name);
      reload();
    } catch (err: any) {
      setMessage(err.message);
    } finally {
      setBusy("");
    }
  };

  const merge = async (candidate: any) => {
    setBusy(candidate.candidate_id);
    try {
      await api.post("/events/" + encodeURIComponent(code) + "/merges", {
        canonical: candidate.left.member_no,
        merged: [candidate.right.member_no],
        note: "疑似重复合并",
      });
      setMessage("已合并，两条报名保留全部身份：" + candidate.left.name);
      reload();
      duplicates.reload();
    } catch (err: any) {
      setMessage(err.message);
    } finally {
      setBusy("");
    }
  };

  const items = data?.items || [];

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="card">
        <h2>报名审核
          <span className="row" style={{ gap: 8 }}>
            <select value={status} onChange={(event) => setStatus(event.target.value)} style={{ width: 120 }}>
              <option value="pending">待审</option>
              <option value="confirmed">已确认</option>
              <option value="rejected">未通过</option>
              <option value="cancelled">已取消</option>
            </select>
            <input
              type="search"
              placeholder="姓名 / 编号 / 手机号"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              style={{ width: 220 }}
            />
          </span>
        </h2>
        {message && <div className="notice ok" style={{ marginBottom: 12 }}>{message}</div>}
        {error && <div className="notice error">{error}</div>}
        <table>
          <thead>
            <tr><th>编号</th><th>姓名</th><th>身份</th><th>状态</th><th>签到处</th><th>联系方式</th><th>操作</th></tr>
          </thead>
          <tbody>
            {items.map((item: any) => (
              <tr key={item.id}>
                <td>{item.member_no}</td>
                <td>{item.name}</td>
                <td>
                  {(item.identities_labels || []).map((label: string) => (
                    <span className="tag" key={label}>{label}</span>
                  ))}
                  {item.identities?.length > 1 && <span className="tag brand">多身份</span>}
                </td>
                <td><span className={"tag " + (item.status === "confirmed" ? "ok" : item.status === "rejected" ? "bad" : "warn")}>{item.status_label}</span></td>
                <td>{item.area || "—"} {item.identity_source === "fallback" && <span className="tag warn">兜底</span>}</td>
                <td>{item.contact?.phone || "—"}</td>
                <td>
                  <div className="row" style={{ gap: 6 }}>
                    <button className="primary" disabled={busy === item.id} onClick={() => decide(item, "approve")}>通过</button>
                    <button className="danger" disabled={busy === item.id} onClick={() => decide(item, "reject")}>拒绝</button>
                  </div>
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr><td colSpan={7} className="hint">没有符合条件的报名</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h2>疑似重复（EVT-10 入口）</h2>
        <p className="hint">同名或手机号后四位相同会被标记；合并后两条记录只保留一条，但身份取并集，历史签到自动挂到主记录。</p>
        {duplicates.error && <div className="notice error">{duplicates.error}</div>}
        <div className="list">
          {(duplicates.data?.items || []).map((candidate: any) => (
            <div className="item" key={candidate.candidate_id}>
              <div>
                <strong>{candidate.left.name}</strong>
                <div className="meta">
                  {candidate.left.member_no}（{candidate.left.identities_labels?.join("/")}，{candidate.left.status_label}）
                  {" ↔ "}
                  {candidate.right.member_no}（{candidate.right.identities_labels?.join("/")}，{candidate.right.status_label}）
                  · 原因 {candidate.reason}
                </div>
              </div>
              <div className="actions">
                <button className="primary" disabled={busy === candidate.candidate_id} onClick={() => merge(candidate)}>合并到左侧</button>
              </div>
            </div>
          ))}
          {duplicates.data && duplicates.data.items?.length === 0 && <p className="hint">暂无待处理重复</p>}
        </div>
      </div>
    </div>
  );
}
