import "./Footer.css";

interface FontCredit {
  family: string;
  licenceHref: string;
}

interface FooterProps {
  commitSha: string;
}

const FONT_CREDITS: readonly FontCredit[] = [
  { family: "Fraunces", licenceHref: "/fonts/fraunces-LICENSE.txt" },
  {
    family: "Noto Serif Devanagari",
    licenceHref: "/fonts/noto-serif-devanagari-LICENSE.txt",
  },
  { family: "IBM Plex Mono", licenceHref: "/fonts/ibm-plex-mono-LICENSE.txt" },
];

const REPO_URL = "https://github.com/NorthCommits/Chillman";

export default function Footer({ commitSha }: FooterProps) {
  return (
    <footer className="site-footer">
      <div className="site-footer-inner">
        <div className="site-footer-row">
          <span className="site-footer-build">
            Build <code>{commitSha}</code>
          </span>
          <a
            className="site-footer-repo"
            href={REPO_URL}
            target="_blank"
            rel="noopener noreferrer"
          >
            GitHub repository
          </a>
        </div>
        <div className="site-footer-row site-footer-credits-row">
          <span className="site-footer-credits-label">Type under open licences</span>
          <ul className="site-footer-credits">
            {FONT_CREDITS.map((credit) => (
              <li key={credit.family}>
                <a href={credit.licenceHref}>{credit.family} OFL licence</a>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </footer>
  );
}
