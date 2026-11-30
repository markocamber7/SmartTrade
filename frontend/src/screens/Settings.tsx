import { Card, Disclaimer, TopBar } from "../components/ui";

export default function Settings() {
  return (
    <>
      <TopBar title="Postavke" />
      <Card>
        <div className="nodata">Uskoro.</div>
      </Card>
      <Disclaimer />
    </>
  );
}
