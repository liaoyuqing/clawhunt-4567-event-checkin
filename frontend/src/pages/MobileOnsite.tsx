import { useState } from "react";
import { api, eventCode } from "../api";
import MobileShell from "./MobileShell";

export default function MobileOnsite() {
  const code = eventCode();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [identity, setIdentity] = useState("guest");
  const [area, setArea] = useState("GUEST");
  const [done, setDone] = useState<any>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      const payload = await api.post("/events/" + encodeURIComponent(code) + "/onsite-participations", {
        name,
        phone,
        identities: [identity],
        area,
        note: "手机端现场新增",
      });
      setDone(payload);
    } catch (err: any) {
      setError(err.status === 403 ? "当前角色无核准权限，请让现场负责人操作" : err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <MobileShell title="现场新增" subtitle={code} back="/m/">
      {done ? (
        <div className="success">
          <div className="big">✓</div>
          <h2>{done.already_exists ? "该人已在场" : "已登记并签到"}</h2>
          <p className="hint">
            {done.name} · {done.member_no} · {done.identity_label} · {done.area}
            <br />
            来源：{done.source_label} · 核准人：{done.approved_by}
          </p>
          <button style={{ marginTop: 12 }} onClick={() => { setDone(null); setName(""); setPhone(""); }}>继续登记</button>
        </div>
      ) : (
        <>
          <div className="m-card">
            <label className="hint">姓名</label>
            <input value={name} onChange={(event) => setName(event.target.value)} placeholder="到场人姓名" />
            <label className="hint" style={{ display: "block", marginTop: 10 }}>手机号（用于去重）</label>
            <input value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="可选" inputMode="tel" />
            <label className="hint" style={{ display: "block", marginTop: 10 }}>身份</label>
            <select value={identity} onChange={(event) => setIdentity(event.target.value)}>
              <option value="guest">嘉宾</option>
              <option value="contestant">选手</option>
              <option value="audience">观众</option>
              <option value="volunteer">志愿者</option>
            </select>
            <label className="hint" style={{ display: "block", marginTop: 10 }}>签到处</label>
            <select value={area} onChange={(event) => setArea(event.target.value)}>
              <option value="GUEST">嘉宾签到处</option>
              <option value="CONTESTANT">选手签到处</option>
              <option value="COMMON">综合签到处</option>
            </select>
            <button className="primary" style={{ marginTop: 14, width: "100%" }} disabled={!name || busy} onClick={submit}>
              核准并签到
            </button>
            <p className="hint" style={{ marginTop: 10 }}>该动作需要 onsite.approve 权限（负责人 / 管理员），志愿者会被拒绝并提示移交。</p>
          </div>
          {error && <div className="notice error">{error}</div>}
        </>
      )}
    </MobileShell>
  );
}
