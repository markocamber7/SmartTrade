import { NavLink } from "react-router-dom";

const I = {
  home: "M3 11l9-7 9 7v9a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1z",
  bell: "M6 8a6 6 0 1112 0c0 7 3 8 3 8H3s3-1 3-8zm4 12a2 2 0 004 0",
  invest: "M4 19h16M6 16V10m4 6V6m4 10v-4m4 4V8",
  trade: "M7 4v16M7 8h-2v6h2m10-10v16m0-12h2v5h-2",
  wallet: "M4 7h14a2 2 0 012 2v9a2 2 0 01-2 2H4zm0 0V6a2 2 0 012-2h10m0 10h.01",
};

function Icon({ d }: { d: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={d} />
    </svg>
  );
}

const items = [
  { to: "/", label: "Pregled", icon: I.home },
  { to: "/obavijesti", label: "Obavijesti", icon: I.bell },
  { to: "/ulaganja", label: "Ulaganja", icon: I.invest },
  { to: "/trading", label: "Trading", icon: I.trade },
  { to: "/portfelj", label: "Portfelj", icon: I.wallet },
];

export function BottomNav() {
  return (
    <nav className="nav" aria-label="Glavna navigacija">
      <div className="nav-inner">
        {items.map((it) => (
          <NavLink key={it.to} to={it.to} end={it.to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
            <Icon d={it.icon} />
            <span>{it.label}</span>
          </NavLink>
        ))}
      </div>
    </nav>
  );
}
