import { useHashRoute } from "./hooks";
import NewRunPage from "./pages/NewRunPage";
import ScenarioPage from "./pages/ScenarioPage";
import RunDetailPage from "./pages/RunDetailPage";
import RunListPage from "./pages/RunListPage";
import SiteCheckPage from "./pages/SiteCheckPage";

export default function App() {
  const route = useHashRoute();
  const detail = route.match(/^\/runs\/([\w-]+)$/);

  let page;
  if (detail) page = <RunDetailPage runId={detail[1]} />;
  else if (route === "/runs") page = <RunListPage />;
  else if (route === "/tests") page = <NewRunPage />;
  else if (route === "/scenarios") page = <ScenarioPage />;
  else page = <SiteCheckPage />;

  const active = (p: string) => {
    if (p === "/runs") return route.startsWith("/runs") ? "active" : "";
    if (p === "/") return route === "/" || route === "" ? "active" : "";
    return route === p ? "active" : "";
  };

  return (
    <>
      <header className="topbar">
        <a href="#/" className="brand">AutoTest</a>
        <nav>
          <a href="#/" className={active("/")}>Site kontrolü</a>
          <a href="#/scenarios" className={active("/scenarios")}>Senaryolar</a>
          <a href="#/tests" className={active("/tests")}>Test paketi</a>
          <a href="#/runs" className={active("/runs")}>Geçmiş</a>
        </nav>
      </header>
      <main className="container">{page}</main>
    </>
  );
}
