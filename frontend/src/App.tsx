import { useEffect, useState } from "react";
import { currentActor, currentRole, eventCode, setEventCode, setSession } from "./api";
import { navigate } from "./hooks";
import DesktopHome from "./pages/DesktopHome";
import Review from "./pages/Review";
import CheckinDesk from "./pages/CheckinDesk";
import Roster from "./pages/Roster";
import MobileHome from "./pages/MobileHome";
import MobileCheckin from "./pages/MobileCheckin";
import MobileScan from "./pages/MobileScan";
import MobileOnsite from "./pages/MobileOnsite";
import MobileOffline from "./pages/MobileOffline";
import CredentialPage from "./pages/CredentialPage";

const DESKTOP_NAV = [
  { path: "/", label: "总览" },
  { path: "/review", label: "报名审核" },
  { path: "/checkin", label: "现场签到台" },
  { path: "/roster", label: "分流名单" },
];

export default function App() {
  const [path, setPath] = useState(window.location.pathname);
  const [role, setRole] = useState(currentRole);
  const [actor, setActor] = useState(currentActor);
  const [code, setCode] = useState(eventCode);

  useEffect(() => {
    const onChange = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onChange);
    return () => window.removeEventListener("popstate", onChange);
  }, []);

  const go = (target: string) => (event: React.MouseEvent) => {
    event.preventDefault();
    navigate(target);
  };

  if (path.startsWith("/m/")) {
    const page = path.split("/")[2] || "";
    if (page === "checkin") return <MobileCheckin />;
    if (page === "scan") return <MobileScan />;
    if (page === "onsite") return <MobileOnsite />;
    if (page === "offline") return <MobileOffline />;
    return <MobileHome />;
  }
  if (path.startsWith("/p/")) {
    return <CredentialPage token={decodeURIComponent(path.slice(3))} />;
  }

  const body = (() => {
    if (path === "/review") return <Review />;
    if (path === "/checkin") return <CheckinDesk />;
    if (path === "/roster") return <Roster />;
    return <DesktopHome />;
  })();

  return (
    <>
      <header className="topbar">
        <div className="brand">EVT-05 · 报名审核与分流签到</div>
        <nav>
          {DESKTOP_NAV.map((item) => (
            <a key={item.path} href={item.path} onClick={go(item.path)} className={path === item.path ? "active" : ""}>
              {item.label}
            </a>
          ))}
          <a href="/m/" onClick={go("/m/")}>手机端</a>
        </nav>
        <div className="spacer" />
        <label className="hint" style={{ color: "#94a3b8" }}>
          活动
          <input
            value={code}
            onChange={(event) => setCode(event.target.value)}
            onBlur={() => setEventCode(code)}
            style={{ width: 150, marginLeft: 6 }}
            aria-label="活动编号"
          />
        </label>
        <select
          value={role}
          onChange={(event) => {
            const next = event.target.value;
            setRole(next);
            setSession(next, actor);
            window.location.reload();
          }}
          aria-label="当前角色"
        >
          <option value="owner">负责人</option>
          <option value="leader">组长</option>
          <option value="operator">运营</option>
          <option value="volunteer">志愿者</option>
        </select>
      </header>
      <main className="shell">{body}</main>
    </>
  );
}
