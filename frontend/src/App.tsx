import Footer from "./components/Footer";
import NavBar from "./components/NavBar";
import Playground from "./pages/Playground";
import Scoreboard from "./pages/Scoreboard";

const COMMIT_SHA = import.meta.env.VITE_COMMIT_SHA ?? "development";

export default function App() {
  const pathname = typeof window === "undefined" ? "/" : window.location.pathname;
  const onScoreboard = pathname === "/scoreboard";
  return (
    <>
      <NavBar pathname={pathname} />
      <main className="page">
        {onScoreboard ? (
          <div className="page-content">
            <Scoreboard />
          </div>
        ) : (
          <Playground />
        )}
      </main>
      <Footer commitSha={COMMIT_SHA} />
    </>
  );
}
