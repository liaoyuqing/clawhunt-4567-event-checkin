import { useState } from "react";
import { api, eventCode } from "../api";
import { fmtTime } from "../hooks";
import MobileShell from "./MobileShell";

export default function MobileCheckin() {
  const code = eventCode();
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [done, setDone] = useState<any>(null);
  const [nextStep, setNextStep] = useState<any>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const search = async () => {
    setError("");
    setSelected(null);
    setDone(null);
    try {
      const data = await api.get("/events/" + encodeURIComponent(code) + "/checkins/lookup?q=" + encodeURIComponent(query));
      setItems(data.items || []);
      if (!data.items?.length) setError("没有找到，请核对姓名或编号");
    } catch (err: any) {
      setError(err.message);
    }
  };

  const checkin = async (item: any) => {
    setBusy(true);
    setError("");
    try {
      const payload = await api.post("/events/" + encodeURIComponent(code) + "/checkins", {
        member_no: item.member_no,
        area: item.area_code || "",
        device_id: "mobile-web",
      });
      setDone(payload);
      setSelected(null);
      const next = await api.get(
        "/events/" + encodeURIComponent(code) + "/next-session?member_no=" + item.member_no + "&area=" + (payload.area?.code || "")
      );
      setNextStep(next);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <MobileShell title="查人签到" subtitle={code} back="/m/">
      {done ? (
        <div className="success">
          <div className="big">✓</div>
          <h2>{done.duplicate ? "已经签到过了" : "签到成功"}</h2>
          <p className="hint">
            {done.name} · {done.identity_label} · {done.area?.name}
            <br />
            {done.duplicate ? "首签：" + fmtTime(done.first_checkin_at) : "签到时间：" + fmtTime(done.first_checkin_at)}
          </p>
          {nextStep && (
            <a className="tile" href={nextStep.url} style={{ marginTop: 14, justifyContent: "center" }}>
              <div className="ico">→</div>
              <div><strong>进入下一环节</strong><span>{nextStep.target}</span></div>
            </a>
          )}
          <button style={{ marginTop: 14 }} onClick={() => { setDone(null); setItems([]); setQuery(""); }}>继续查人</button>
        </div>
      ) : (
        <>
          <div className="row" style={{ marginBottom: 12 }}>
            <input
              className="grow"
              type="search"
              placeholder="输入姓名、编号或手机号后四位"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => event.key === "Enter" && search()}
            />
            <button className="primary" onClick={search}>查找</button>
          </div>
          {error && <div className="notice error">{error}</div>}
          <div className="list">
            {items.map((item) => (
              <div className="m-card" key={item.member_no}>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <div>
                    <div className="m-name">{item.name}</div>
                    <div className="hint">{item.member_no} · {item.identity_label} · {item.status_label}</div>
                    <div className="hint">应到：{item.area || "任意签到处"}{item.checked_in ? " · 已签到 " + item.checkin_area : ""}</div>
                  </div>
                  {item.status === "confirmed" ? (
                    <button className="primary" disabled={busy} onClick={() => checkin(item)}>
                      {item.checked_in ? "重复签到" : "签到"}
                    </button>
                  ) : (
                    <button disabled>不可签到</button>
                  )}
                </div>
                {item.status !== "confirmed" && (
                  <div className="notice warn" style={{ marginTop: 10 }}>
                    状态为{item.status_label}，请移交现场负责人处理。
                  </div>
                )}
              </div>
            ))}
          </div>
        </>
      )}
    </MobileShell>
  );
}
