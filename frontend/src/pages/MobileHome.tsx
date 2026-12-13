import { api, eventCode } from "../api";
import { useAsync } from "../hooks";
import MobileShell from "./MobileShell";

export default function MobileHome() {
  const code = eventCode();
  const { data } = useAsync(() => api.get("/events/" + encodeURIComponent(code)), [code]);
  const stats = data?.stats || {};

  return (
    <MobileShell title="现场签到" subtitle={data?.name || code}>
      <div className="m-card">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div>
            <div className="stat">{stats.attended ?? "-"}</div>
            <div className="stat-label">已到场</div>
          </div>
          <div>
            <div className="stat">{stats.confirmed ?? "-"}</div>
            <div className="stat-label">已确认</div>
          </div>
          <div>
            <div className="stat">{stats.pending ?? "-"}</div>
            <div className="stat-label">待审</div>
          </div>
        </div>
      </div>

      <div className="tiles">
        <a className="tile" href="/m/checkin">
          <div className="ico">查</div>
          <div><strong>查人签到</strong><span>姓名 / 编号 / 手机号后四位</span></div>
        </a>
        <a className="tile" href="/m/scan">
          <div className="ico">扫</div>
          <div><strong>扫码签到</strong><span>扫描个人凭证二维码（可粘贴凭证串）</span></div>
        </a>
        <a className="tile" href="/m/onsite">
          <div className="ico">新</div>
          <div><strong>现场新增</strong><span>未报名到场，需负责人核准</span></div>
        </a>
        <a className="tile" href="/m/offline">
          <div className="ico">补</div>
          <div><strong>离线补录</strong><span>断网签到的勾选表，重复上传不增人</span></div>
        </a>
      </div>
      <p className="hint" style={{ marginTop: 16 }}>
        为 375 竖屏优先设计；全程只显示姓名与编号，不展示手机号与邮箱。
      </p>
    </MobileShell>
  );
}
