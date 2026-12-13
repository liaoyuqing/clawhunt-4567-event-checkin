import { useState } from "react";
import { api, eventCode } from "../api";
import MobileShell from "./MobileShell";

export default function MobileScan() {
  const code = eventCode();
  const [token, setToken] = useState("");
  const [done, setDone] = useState<any>(null);
  const [error, setError] = useState("");
  const [nextStep, setNextStep] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      const payload = await api.post("/events/" + encodeURIComponent(code) + "/checkins", {
        token: token.trim(),
        device_id: "mobile-scan",
      });
      setDone(payload);
      const next = await api.get("/events/" + encodeURIComponent(code) + "/next-session?member_no=" + payload.participation_no);
      setNextStep(next);
    } catch (err: any) {
      setError(err.payload?.code === "credential_not_found" ? "凭证无效，请到签到处人工核对或移交负责人" : err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <MobileShell title="扫码签到" subtitle={code} back="/m/">
      <div className="m-card">
        <p className="hint">
          现场用手机摄像头扫描参与者凭证二维码；浏览器无摄像头时，可把二维码内容（/p/ 后面的凭证串）粘贴到下面。
        </p>
        <input
          type="text"
          placeholder="粘贴凭证串"
          value={token}
          onChange={(event) => setToken(event.target.value)}
        />
        <button className="primary" style={{ marginTop: 12, width: "100%" }} disabled={!token || busy} onClick={submit}>
          确认签到
        </button>
      </div>
      {error && <div className="notice error">{error}</div>}
      {done && (
        <div className="m-card success">
          <div className="big">✓</div>
          <h2>{done.duplicate ? "已经签到过了" : "签到成功"}</h2>
          <p className="hint">{done.name} · {done.identity_label} · {done.area?.name}</p>
          {nextStep && (
            <a className="tile" href={nextStep.url} style={{ marginTop: 12 }}>
              <div className="ico">→</div>
              <div><strong>进入下一环节</strong><span>{nextStep.target}</span></div>
            </a>
          )}
        </div>
      )}
    </MobileShell>
  );
}
