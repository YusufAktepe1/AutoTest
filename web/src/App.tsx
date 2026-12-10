import { useHashRoute } from "./hooks";
import NewRunPage from "./pages/NewRunPage";
import RunDetailPage from "./pages/RunDetailPage";
import RunListPage from "./pages/RunListPage";

export default function App() {
  const route = useHashRoute();
  const detail = route.match(/^\/runs\/([\w-]+)$/);

  let page;
  if (detail) page = <RunDetailPage runId={detail[1]} />;
  else if (route === "/runs") page = <RunListPage />;
  else page = <NewRunPage />;

  const active = (p: string) => (p === "/runs" ? route.startsWith("/runs") : route === p) ? "active" : "";

  return (
    <>
      <header className="topbar">
        <a href="#/" className="brand">AutoTest</a>
        <nav>
          <a href="#/" className={active("/")}>Yeni çalıştırma</a>
          <a href="#/runs" className={active("/runs")}>Geçmiş</a>
        </nav>
      </header>
      <main className="container">{page}</main>
    </>
  );
}
