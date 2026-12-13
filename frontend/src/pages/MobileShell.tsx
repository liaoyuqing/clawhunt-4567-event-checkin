import { ReactNode } from "react";

export default function MobileShell({ title, subtitle, children, back }: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  back?: string;
}) {
  return (
    <div className="phone">
      <header className="m-top">
        {back && (
          <a className="m-back" href={back}>
            ←
          </a>
        )}
        <div>
          <div className="title">{title}</div>
          {subtitle && <div className="sub">{subtitle}</div>}
        </div>
      </header>
      <div className="phone-body">{children}</div>
    </div>
  );
}
