import "./NavBar.css";

interface NavLink {
  href: string;
  label: string;
  external?: boolean;
  hideOnNarrow?: boolean;
}

interface NavBarProps {
  pathname: string;
}

const NAV_LINKS: readonly NavLink[] = [
  { href: "/", label: "Playground" },
  { href: "/scoreboard", label: "Scoreboard" },
  {
    href: "https://github.com/NorthCommits/Chillman",
    label: "GitHub",
    external: true,
    hideOnNarrow: true,
  },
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
            const current = !link.external && link.href === pathname;
            const className = link.hideOnNarrow
              ? "navbar-link navbar-link--hide-on-narrow"
              : "navbar-link";
            return (
              <li key={link.href}>
                <a
                  href={link.href}
                  aria-current={current ? "page" : undefined}
                  className={className}
                  {...(link.external
                    ? { target: "_blank", rel: "noopener noreferrer" }
                    : {})}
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
