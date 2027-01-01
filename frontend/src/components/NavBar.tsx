import "./NavBar.css";

interface NavLink {
  href: string;
  label: string;
}

interface NavBarProps {
  pathname: string;
}

const NAV_LINKS: readonly NavLink[] = [
  { href: "/", label: "Playground" },
  { href: "/scoreboard", label: "Scoreboard" },
];

export default function NavBar({ pathname }: NavBarProps) {
  return (
    <nav className="navbar" aria-label="Primary">
      <div className="navbar-inner">
        <a className="navbar-wordmark" href="/">
          Chilman
        </a>
        <ul className="navbar-links">
          {NAV_LINKS.map((link) => {
            const current = link.href === pathname;
            return (
              <li key={link.href}>
                <a
                  href={link.href}
                  aria-current={current ? "page" : undefined}
                  className="navbar-link"
                >
                  {link.label}
                </a>
              </li>
            );
          })}
        </ul>
      </div>
    </nav>
  );
}
