import { Route, Routes } from "react-router-dom";
import { BottomNav } from "./components/Nav";
import Overview from "./screens/Overview";
import InstrumentDetail from "./screens/InstrumentDetail";
import Notifications from "./screens/Notifications";
import Investments from "./screens/Investments";
import Trading from "./screens/Trading";
import Portfolio from "./screens/Portfolio";
import Settings from "./screens/Settings";

export default function App() {
  return (
    <>
      <main className="app">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/instrument/:symbol" element={<InstrumentDetail />} />
          <Route path="/obavijesti" element={<Notifications />} />
          <Route path="/ulaganja" element={<Investments />} />
          <Route path="/trading" element={<Trading />} />
          <Route path="/portfelj" element={<Portfolio />} />
          <Route path="/postavke" element={<Settings />} />
        </Routes>
      </main>
      <BottomNav />
    </>
  );
}
