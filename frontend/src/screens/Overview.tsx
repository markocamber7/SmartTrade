import { Card, Disclaimer, TopBar } from "../components/ui";

export default function Overview() {
  return (
    <>
      <TopBar title="Pregled" />
      <Card>
        <div className="nodata">Uskoro.</div>
      </Card>
      <Disclaimer />
    </>
  );
}
