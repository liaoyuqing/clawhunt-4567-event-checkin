import { useEffect, useState } from "react";
import { api } from "../api";

export default function CredentialPage({ token }: { token: string }) {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get("/credentials/" + encodeURIComponent(token))
      .then(setData)
      .catch((err) => setError(err.message));
  }, [token]);

  return (
    <div className="phone">
      <header className="m-top">
        <div>
          <div className="title">我的参会凭证</div>
          <div className="sub">现场出示二维码即可签到</div>
        </div>
      </header>
      <div className="phone-body">
        {error && <div className="notice error">{error}</div>}
        {!data && !error && <p className="hint">加载中…</p>}
        {data && (
          <>
            <div className="m-card" style={{ textAlign: "center" }}>
              <div className="m-name" style={{ fontSize: 24 }}>{data.name}</div>
              <div className="hint">{data.event.name}</div>
              <div style={{ margin: "10px 0" }}>
                {(data.identities_labels || []).map((label: string) => <span className="tag brand" key={label}>{label}</span>)}
                <span className={"tag " + (data.valid ? "ok" : "bad")}>{data.valid ? "可签到" : "不可签到"}</span>
              </div>
              <img
                src={"/api/v1/credentials/" + encodeURIComponent(token) + "/qr.png"}
                alt="签到二维码"
                width={220}
                height={220}
                style={{ borderRadius: 12, border: "1px solid #e2e8f0" }}
              />
              <p className="hint">
                编号 {data.status_label} · 有效期至 {data.expires_at}
                {data.checked_in ? " · 已于 " + data.checked_in_at + " 在 " + data.checkin_area + " 签到" : ""}
              </p>
            </div>
            <p className="hint" style={{ textAlign: "center" }}>
              页面只展示姓名与身份，不含手机号与邮箱；截图请勿包含他人信息。
            </p>
          </>
        )}
      </div>
    </div>
  );
}
