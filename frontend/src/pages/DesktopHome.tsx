import { api, eventCode } from "../api";
import { useAsync } from "../hooks";

export default function DesktopHome() {
  const code = eventCode();
  const { data, error, loading } = useAsync(() => api.get("/events/" + encodeURIComponent(code)), [code]);

  if (loading) return <p className="hint">加载中…</p>;
  if (error) return <div className="notice error">{error}（确认活动编号与后端是否已启动）</div>;

  const stats = data.stats || {};
  const areas = data.areas || [];
  const rules = data.rules || [];

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div>
        <h1>{data.name}</h1>
        <p className="hint">
          活动编号 {data.code} · 场馆 {data.venue} · 时区 {data.timezone} · 开赛 {data.starts_at || "未设置"}
        </p>
      </div>

      <div className="grid cols-4">
        {[
          ["报名总数", stats.registered],
          ["已确认", stats.confirmed],
          ["已到场", stats.attended],
          ["待审核", stats.pending],
          ["未通过", stats.rejected],
          ["已取消", stats.cancelled],
          ["工作人员（不计）", stats.staff_excluded],
          ["到场率", stats.attended_ratio != null ? (stats.attended_ratio * 100).toFixed(1) + "%" : "-"],
        ].map(([label, value]) => (
          <div className="card" key={String(label)}>
            <div className="stat">{value ?? "-"}</div>
            <div className="stat-label">{label}</div>
          </div>
        ))}
      </div>

      <div className="grid cols-2">
        <section className="card">
          <h2>签到处与分流规则</h2>
          <table>
            <thead>
              <tr><th>签到处</th><th>代码</th><th>按身份分流</th></tr>
            </thead>
            <tbody>
              {areas.map((area: any) => (
                <tr key={area.id}>
                  <td>{area.name}</td>
                  <td>{area.code}</td>
                  <td>
                    {rules.filter((rule: any) => rule.area_id === area.id).map((rule: any) => (
                      <span className="tag brand" key={rule.identity}>{rule.identity}</span>
                    )) || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="hint">
            一个人可以同时是选手与嘉宾；分流按规则表优先，未配置时按 嘉宾 &gt; 选手 &gt; 观众 &gt; 志愿者 兜底，页面显示“兜底”标记。
          </p>
        </section>

        <section className="card">
          <h2>快捷入口</h2>
          <div className="list">
            <div className="item">
              <div>
                <strong>报名审核</strong>
                <div className="meta">待审报名、疑似重复、双身份合并</div>
              </div>
              <a className="tag brand" href="/review">打开</a>
            </div>
            <div className="item">
              <div>
                <strong>现场签到台</strong>
                <div className="meta">三个签到处实时流水、人工查人、补录与导出</div>
              </div>
              <a className="tag brand" href="/checkin">打开</a>
            </div>
            <div className="item">
              <div>
                <strong>分流名单</strong>
                <div className="meta">最小字段导出、身份构成、一人只计一次</div>
              </div>
              <a className="tag brand" href="/roster">打开</a>
            </div>
            <div className="item">
              <div>
                <strong>手机端</strong>
                <div className="meta">375 竖屏：查人 → 签到 → 下一环节，现场新增与补录</div>
              </div>
              <a className="tag brand" href="/m/">打开</a>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
