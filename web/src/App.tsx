import Playground from "./pages/Playground";
import Scoreboard from "./pages/Scoreboard";

export default function App() {
  const onScoreboard = window.location.pathname === "/scoreboard";
  return (
    <>
      <nav>
        <a href="/">Playground</a> | <a href="/scoreboard">Scoreboard</a>
      </nav>
      {onScoreboard ? <Scoreboard /> : <Playground />}
    </>
  );
}
